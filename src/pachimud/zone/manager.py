from typing import TYPE_CHECKING
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from logging import getLogger
from random import random

from pachimud.common.helpers.online import online_characters
from pachimud.common.helpers.area import area_from_filename
from pachimud.config.loader import load_yaml
from pachimud.object.object import Object
from pachimud.server.base_manager import BaseManager
from pachimud.hooks import ZONE_LOADERS
from pachimud.quest import registry as quests
from pachimud.spec.catalog import mob_triggers
from pachimud.trigger import programs
from pachimud.transport import service as transports
from pachimud.weather.events import emit
from pachimud.zone.lazy_rooms import LazyRooms
from pachimud.zone.enums import ZoneResetMode
from pachimud.zone.room.enums import Direction
from pachimud.zone.room.room import VOID_ROOM, VOID_ROOM_ID, Room
from pachimud.zone.room.schema.loader_room import LoaderRoomsFile
from pachimud.zone.schema.loader_zone import LoaderResetFile, LoaderZone
from pachimud.zone.zone import (
    Zone,
    ZoneResetContent,
    ZoneResetDoor,
    ZoneResetMob,
    ZoneResetObject,
    ZoneResetObjectInventory,
)
from pachimud.trigger import engine

if TYPE_CHECKING:
    from pachimud.zone.schema.loader_zone import LoaderResetContent


log = getLogger(__name__)


def _contents(items: "list[LoaderResetContent]") -> list[ZoneResetContent]:
    """Converte, anche annidati, gli oggetti dentro un contenitore del file dei reset."""
    return [ZoneResetContent(obj_vnum=i.obj_vnum, max_existing=i.max_existing, contains=_contents(i.contains), repop_percent=list(i.repop_percent))
            for i in items for _ in range(i.count)]


def repop_roll(percent: list[float], existing: int) -> bool:
    """Il repop a percentuale: la copia numero `existing + 1` si carica con la probabilita' `percent[existing]` (l'ultima per tutte le
    successive); senza percentuali si carica sempre."""
    return not percent or random() * 100 < percent[min(existing, len(percent) - 1)]


@dataclass(slots=True)
class ZoneManager(BaseManager):
    """Manager for handling zone-related operations."""

    zones: dict[int, "Zone"] = field(default_factory=dict)
    rooms: LazyRooms = field(default_factory=LazyRooms)
    """Le stanze caricate e, su richiesta, quelle che crea un fornitore di un'estensione (le celle della wild)."""
    resets_loaded: dict[int, int] = field(default_factory=dict)
    """vnum -> `id` della `Zone` di cui i reset sono gia' stati letti dai YAML (una `Zone` ricreata da `load_zones` li rilegge)."""
    ages: dict[int, int] = field(default_factory=dict)
    """Minuti dall'ultimo reset di ogni zona."""

    def update_zones(self) -> None:
        """Una volta al minuto: la zona invecchia fino a `lifespan_minutes`, poi si resetta (sempre con
        `ALWAYS`, solo senza giocatori con `EMPTY`, mai con `NEVER`); con `EMPTY` aspetta, con l'eta' al massimo. Tutto di fila."""
        for _ in self.update_steps():
            pass

    def update_steps(self) -> Iterator[None]:
        """`update_zones` come generatore: cede (`yield`) dopo ogni reset, cosi' il Ticker fa rispondere i giocatori fra un reset e
        l'altro invece di fermarli per tutti i reset del minuto (`Ticker.update_zones`)."""
        cap = getattr(getattr(getattr(self.srv, "cfg", None), "performance", None), "max_zone_resets_per_minute", 0)
        done = 0
        for zone in list(self.zones.values()):  # una copia: mentre cede, `reload_zone` o `content.reload` possono cambiare le zone
            if not zone.rooms or zone.reset_mode == ZoneResetMode.NEVER:
                continue
            if zone.vnum not in self.ages and zone.lifespan_minutes > 1:
                self.ages[zone.vnum] = zone.vnum % zone.lifespan_minutes  # eta' sfalsate: non resettano tutte nello stesso minuto
            age = self.ages.get(zone.vnum, 0)
            if age < zone.lifespan_minutes:
                self.ages[zone.vnum] = age + 1
            elif cap and done >= cap:
                continue  # scaduta, ma il tetto del minuto e' raggiunto: riprova al prossimo
            elif zone.reset_mode == ZoneResetMode.ALWAYS or not any(not c.is_mob for r in zone.rooms.values() for c in r.characters_present):
                self.reset_zone(zone)
                self.ages[zone.vnum] = 0
                done += 1
                yield

    def get(self, room_vnum: int) -> Room:
        """Stanza con quel vnum, caricandone la zona se serve; `VOID_ROOM` se non esiste."""
        if (room := dict.get(self.rooms, room_vnum)) is not None:  # la stanza e' gia' in memoria: `Creature.room` passa di qui di continuo
            return room
        if room_vnum not in self.rooms and room_vnum != VOID_ROOM_ID:
            self.load_zone_by_room(room_vnum)
        if room_vnum not in self.rooms and room_vnum != VOID_ROOM_ID:
            log.warning("Stanza %s inesistente: uso VOID_ROOM.", room_vnum)
        return self.rooms.get(room_vnum, VOID_ROOM)

    def load_zone_rooms(self, zone: Zone) -> None:
        """Carica le stanze della zona dai file `room*.yaml`, poi le estensioni di zona (`ZONE_LOADERS`)."""
        for room_file in zone.files("room*.yaml"):
            rooms = load_yaml(room_file, LoaderRoomsFile)
            rooms.area = rooms.area or area_from_filename(room_file, room_file.stem)
            for room in rooms.rooms:
                self.rooms[room.vnum] = Room.load_from_proto(room)
                self.rooms[room.vnum].zone = zone
                self.rooms[room.vnum].zone_id = zone.vnum  # prima restava 0: `STAY_ZONE`, `scan`, `track` e i terremoti non vedevano i confini
                self.rooms[room.vnum].manager = self
                zone.rooms[room.vnum] = self.rooms[room.vnum]
        for loader in list(ZONE_LOADERS.values()):  # le estensioni leggono i loro file di zona (`zone_loader`)
            loader(zone, self)

    def load_zones(self) -> None:
        """Carica le zone dai `zone.yaml` dei percorsi di definizione (anche `extends_zone`) e i prototipi."""
        for zone_file in (f for root in self.cfg.definition_roots for f in sorted((root / "zones").rglob("zone.yaml"))):
            zone = load_yaml(zone_file, LoaderZone)
            if zone.enabled is False:
                self.zones.pop(zone.vnum, None)  # una zona disabilitata in uno strato successivo toglie quella gia' definita
                continue
            if zone.extends_zone is not None:  # estende una zona gia' definita invece di crearne una
                if (base := self.zones.get(zone.extends_zone)) is None:
                    raise ValueError(f"{zone_file}: extends_zone {zone.extends_zone}, che non e' definita")
                base.extra_paths.append(str(zone_file.parent))
                continue
            zone.name = zone.name or zone_file.parent.name
            self.zones[zone.vnum] = Zone(
                **zone.model_dump(exclude={"reset_mode", "path", "extends_zone"}),
                reset_mode=ZoneResetMode[zone.reset_mode],
                path=str(zone_file.parent),
            )
        for zone in self.zones.values():  # i prototipi di tutte le zone: servono a ricreare gli inventari salvati (le stanze restano pigre)
            self.load_prototypes(zone)

    def load_prototypes(self, zone: Zone) -> None:
        """Carica mob e oggetti della zona senza stanze ne' reset (`prototypes_only`); uno strato successivo li sostituisce."""
        if (objects := getattr(self.srv, "object_manager", None)) and (mobs := getattr(self.srv, "mob_manager", None)):
            objects.load_zone_objects(zone)
            mobs.load_zone_mobs(zone)

    def load_zone_by_room(self, room_vnum: int) -> Zone | None:
        """Carica e restituisce la zona che comprende la stanza `room_vnum`; None se nessuna la comprende o se il caricamento fallisce."""
        if room_vnum and room_vnum in self.rooms:
            return self.rooms[room_vnum].zone
        if not self.zones:
            self.load_zones()
        for zone in self.zones.values():
            if not zone.prototypes_only and zone.bottom_vnum <= room_vnum <= zone.top_vnum:
                try:
                    self.load_zone(zone)
                except Exception:
                    log.exception("Zona %s (%s) non caricata: la stanza %s resta inesistente", zone.name, zone.path, room_vnum)
                    for vnum in list(zone.rooms):  # niente zona a meta': al prossimo accesso si riprova
                        self.rooms.pop(vnum, None)
                    zone.rooms.clear()
                    return None
                return zone
        log.error("Stanza %s: nessuna zona la comprende (controlla bottom_vnum/top_vnum e i percorsi in definition_path)", room_vnum)
        return None

    def load_zone(self, zone: Zone) -> Zone | None:
        """Carica la zona per intero (stanze, mob, oggetti, reset, oggetti salvati) e ne fa il primo reset."""
        if zone.rooms:
            return zone
        self.load_zone_rooms(zone)
        self.srv.object_manager.load_zone_objects(zone)
        self.srv.mob_manager.load_zone_mobs(zone)
        self.load_zone_resets(zone)
        self._restore_saved_rooms(zone)
        self.reset_zone(zone, first=True)
        return zone

    def _restore_saved_rooms(self, zone: Zone) -> None:
        """Rimette a terra gli oggetti salvati delle stanze `SAVE_ROOM` della zona, prima del reset."""
        if store := getattr(self.srv, "room_store", None):
            store.restore(zone.rooms.values())

    def reload_zone(self, zone: Zone) -> Zone:
        """Rilegge dai YAML stanze, prototipi e reset della zona e rifa' il reset.

        I giocatori restano dove sono (se la loro stanza esiste ancora); mob e oggetti
        della zona vengono ricreati. Se un file non e' valido solleva l'eccezione e lascia
        la zona com'era (stanze, prototipi e reset precedenti)."""
        old_rooms = dict(zone.rooms)
        if store := getattr(self.srv, "room_store", None):
            store.snapshot(old_rooms.values())  # gli oggetti a terra di adesso, non quelli dell'ultimo salvataggio
        old_mob_protos = dict(self.srv.mob_manager.mobs_protos)
        old_obj_protos = dict(self.srv.object_manager.objects_protos)
        old_resets = (list(zone.resets.mobs), list(zone.resets.objects), list(zone.resets.doors))
        try:
            for vnum in old_rooms:
                self.rooms.pop(vnum, None)
            zone.rooms.clear()
            self.load_zone_rooms(zone)
            self.srv.object_manager.load_zone_objects(zone)
            self.srv.mob_manager.load_zone_mobs(zone)
            self.load_zone_resets(zone)
        except Exception:
            for vnum in list(zone.rooms):
                self.rooms.pop(vnum, None)
            zone.rooms.clear()
            zone.rooms.update(old_rooms)
            self.rooms.update(old_rooms)
            self.srv.mob_manager.mobs_protos = old_mob_protos
            self.srv.object_manager.objects_protos = old_obj_protos
            zone.resets.mobs[:], zone.resets.objects[:], zone.resets.doors[:] = old_resets
            raise
        for mob in list(zone.mobs.values()):
            self.srv.mob_manager.mobs.pop(mob.instance_id, None)  # un mob morto ne e' gia' uscito
        for obj in list(zone.objects):
            self.srv.object_manager.objects.pop(obj, None)
        zone.mobs.clear()
        zone.objects.clear()
        for vnum, room in old_rooms.items():
            if (new := self.rooms.get(vnum)) is not None:  # `rooms.get` ricrea anche le celle di wild dove c'era qualcuno
                new.characters_present.extend(c for c in room.characters_present if not c.is_mob)
        self.refresh_triggers()
        self._restore_saved_rooms(zone)
        self.reset_zone(zone)
        quests.invalidate(self.srv)
        programs.invalidate(self.srv)
        transports.invalidate(self.srv)
        emit("zone_reload", self.srv)
        return zone

    def refresh_triggers(self) -> None:
        """Dopo una ricarica a caldo i mob e gli oggetti che ci sono gia' (anche quelli di altre zone o addosso ai giocatori)
        usano i trigger dei prototipi appena letti: ai mob si ricopiano, agli oggetti si riaggancia il prototipo."""
        mobs, objects = self.srv.mob_manager, self.srv.object_manager
        for mob in mobs.mobs.values():
            if (proto := mobs.mobs_protos.get(mob.vnum)) is not None:
                mob.triggers = mob_triggers(proto)
        for obj in self._objects_in_world():
            if (proto := objects.objects_protos.get(obj.vnum)) is not None:
                obj.proto = proto

    def load_zone_resets(self, zone: Zone) -> None:
        """Rilegge i reset della zona dai file `reset*.yaml`, sostituendo quelli precedenti."""
        zone.resets.mobs.clear()
        zone.resets.objects.clear()
        zone.resets.doors.clear()
        for rest_file in zone.files("reset*.yaml"):
            resets = load_yaml(rest_file, LoaderResetFile)
            resets.area = resets.area or area_from_filename(rest_file, rest_file.stem)
            zone.resets.objects.extend(
                [
                    ZoneResetObject(
                        **obj.model_dump(exclude={"contains", "count"}),
                        contains=_contents(obj.contains),
                    )
                    for obj in resets.resets.objects
                    for _ in range(obj.count)
                ]
            )
            zone.resets.mobs.extend(
                [
                    ZoneResetMob(
                        **mob.model_dump(exclude={"inventory", "count"}),
                        inventory=[
                            ZoneResetObjectInventory(**inv.model_dump(exclude={"contains", "count"}), contains=_contents(inv.contains))
                            for inv in mob.inventory
                            for _ in range(inv.count)
                        ],
                    )
                    for mob in resets.resets.mobs
                    for _ in range(mob.count)
                ]
            )
            zone.resets.doors.extend([ZoneResetDoor(**door.model_dump()) for door in resets.resets.doors])
        self.resets_loaded[zone.vnum] = id(zone)

    def _objects_in_world(self) -> Iterator[Object]:
        """Ogni oggetto esistente (stanze, mob, giocatori, contenuti annidati)."""

        def walk(objs: Iterable[Object]) -> Iterator[Object]:
            for o in objs:
                yield o
                yield from walk(o.contents)

        for room in self.rooms.values():
            yield from walk(room.objects_present)
        holders = [*self.srv.mob_manager.mobs.values()]
        holders += online_characters(self.srv)
        for holder in holders:
            yield from walk([*holder.inventory, *holder.equipped.values()])

    def _count_objects(self) -> dict[int, int]:
        """Quanti oggetti per vnum esistono (come contare `_objects_in_world`), con una pila al posto dei
        generatori annidati: la scansione e' il costo maggiore di un reset di zona."""
        counts: dict[int, int] = {}
        get = counts.get
        pile: list[Object] = []
        for room in self.rooms.values():
            pile.extend(room.objects_present)
        for mob in self.srv.mob_manager.mobs.values():
            pile.extend(mob.inventory)
            pile.extend(mob.equipped.values())
        for p in self.srv.pcs.values():
            if (holder := getattr(p, "character", None)) is not None:
                pile.extend(holder.inventory)
                pile.extend(holder.equipped.values())
        while pile:
            o = pile.pop()
            vnum = o.proto.vnum
            counts[vnum] = get(vnum, 0) + 1
            if o.contents:
                pile.extend(o.contents)
        return counts

    def _new_object(self, vnum: int) -> Object | None:
        """Una copia dell'oggetto per i reset, o `None` (con un avviso) se il prototipo non esiste: un vnum sbagliato non ferma la zona."""
        try:
            return self.srv.object_manager.get_new_instance(vnum)
        except ValueError:
            log.warning("Reset: l'oggetto %s non esiste, saltato.", vnum)
            return None

    def _fill(self, zone: Zone, container: Object, contents: list[ZoneResetContent], counts: dict[int, int]) -> None:
        """Il comando `P`: mette dentro `container` gli oggetti che mancano (meno di `max_existing` nel mondo)."""
        for item in contents:
            if item.max_existing and counts.get(item.obj_vnum, 0) >= item.max_existing:
                continue
            if not repop_roll(item.repop_percent, counts.get(item.obj_vnum, 0)):
                continue
            if obj := self._new_object(item.obj_vnum):
                zone.objects[obj.instance_id] = obj
                container.contents.append(obj)
                counts[obj.vnum] = counts.get(obj.vnum, 0) + 1
                self._fill(zone, obj, item.contains, counts)

    def _reset_objects(self, zone: Zone, counts: dict[int, int]) -> None:
        """I reset degli oggetti a terra: solo se ne mancano (tetto nel mondo e nella stanza) e passa il tiro di ripopolamento."""
        in_room: dict[tuple[int, int], int] = {}
        for room_vnum in {r.room_vnum for r in zone.resets.objects if r.room_limit}:  # solo le stanze che i reset guardano
            if (room := self.rooms.get(room_vnum)) is not None:
                for o in room.objects_present:
                    in_room[(room_vnum, o.vnum)] = in_room.get((room_vnum, o.vnum), 0) + 1
        for obj_reset in zone.resets.objects:
            room = self.rooms.get(obj_reset.room_vnum)
            key = (obj_reset.room_vnum, obj_reset.obj_vnum)
            if room is None or (obj_reset.max_existing and counts.get(obj_reset.obj_vnum, 0) >= obj_reset.max_existing):
                continue
            if obj_reset.room_limit and in_room.get(key, 0) >= obj_reset.room_limit:
                continue
            if not repop_roll(obj_reset.repop_percent, counts.get(obj_reset.obj_vnum, 0)):
                continue
            if obj := self._new_object(obj_reset.obj_vnum):
                zone.objects[obj.instance_id] = obj
                room.objects_present.append(obj)
                counts[obj.vnum] = counts.get(obj.vnum, 0) + 1
                in_room[key] = in_room.get(key, 0) + 1
                self._fill(zone, obj, obj_reset.contains, counts)

    def _reset_mobs(self, zone: Zone, counts: dict[int, int]) -> None:
        """I reset dei mob (con inventario ed equipaggiamento): solo se ne mancano nel mondo e nella stanza."""
        wanted = {r.mob_vnum for r in zone.resets.mobs}  # una scansione per reset, e si contano solo i mob che i reset guardano
        mobs_here: Counter[tuple[int | None, int]] = Counter()
        mobs_alive: Counter[int] = Counter()
        for m in self.srv.mob_manager.mobs.values():
            if m.vnum in wanted:
                mobs_here[(m.current_room_vnum, m.vnum)] += 1
                mobs_alive[m.vnum] += 1
        for mob_reset in zone.resets.mobs:
            alive = mobs_alive[mob_reset.mob_vnum]
            here = mobs_here[(mob_reset.room_vnum, mob_reset.mob_vnum)]
            if mob_reset.room_vnum not in self.rooms:
                continue
            if (mob_reset.max_existing and alive >= mob_reset.max_existing) or (
                mob_reset.room_limit and here >= mob_reset.room_limit
            ):
                continue
            if not repop_roll(mob_reset.repop_percent, alive):
                continue
            if mob := self.srv.mob_manager.get_new_instance(mob_reset.mob_vnum):
                mobs_alive[mob.vnum] += 1
                mobs_here[(mob_reset.room_vnum, mob.vnum)] += 1
                zone.mobs[mob.instance_id] = mob
                mob.home_vnum = mob_reset.room_vnum
                mob.move_to_room(mob_reset.room_vnum)
                for inv_reset in mob_reset.inventory:
                    if inv_reset.max_existing and counts.get(inv_reset.obj_vnum, 0) >= inv_reset.max_existing:
                        continue  # `G`/`E`: anche l'inventario dei mob rispetta il tetto nel mondo
                    if not repop_roll(inv_reset.repop_percent, counts.get(inv_reset.obj_vnum, 0)):
                        continue
                    if obj := self._new_object(inv_reset.obj_vnum):
                        if inv_reset.wear_slot:
                            mob.equip(obj, inv_reset.wear_slot)
                        else:
                            mob.inventory.append(obj)
                        counts[obj.vnum] = counts.get(obj.vnum, 0) + 1
                        self._fill(zone, obj, inv_reset.contains, counts)

    def _reset_doors(self, zone: Zone) -> None:
        """I reset delle porte: aperte o chiuse a chiave come nei dati."""
        for door_reset in zone.resets.doors:
            if door_reset.room_vnum in self.rooms:
                room = self.rooms[door_reset.room_vnum]
                direction = Direction[door_reset.direction.upper()]
                if direction in room.exits:
                    exit = room.exits[direction]
                    exit.is_open = door_reset.state == "OPEN"
                    exit.is_locked = door_reset.state == "LOCKED"

    def reset_zone(self, zone: Zone, first: bool = False) -> None:
        """Il reset: aggiunge cio' che manca, senza togliere nulla. Un oggetto o un mob si crea solo se ne
        esistono meno di `max_existing` nel mondo (`None`/0 = nessun limite) e meno di `room_limit` nella stanza.
        Gli oggetti posati dai giocatori (stanza donazioni compresa) restano dove sono.
        Alla fine scattano i trigger `reset` (e, se la zona si apre la prima volta con `first`, prima `init`: conta come primo reset)."""
        if self.resets_loaded.get(zone.vnum) != id(zone):  # i YAML si leggono una volta; `reload_zone` li rilegge
            self.load_zone_resets(zone)
        counts = self._count_objects()
        self._reset_objects(zone, counts)
        self._reset_mobs(zone, counts)
        self._reset_doors(zone)

        if first:
            engine.zone_event(self.srv, zone, "init")
        engine.zone_event(self.srv, zone, "reset")
