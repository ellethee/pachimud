from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from itertools import groupby
from logging import getLogger
from typing import TYPE_CHECKING, Any, Self

from tabulate import tabulate

from .enums import Direction, DoorFlag, SectorType
from .flag_helpers import canonical_flag, room_has_flag
from pachimud.common.helpers.local_text import text_for
from pachimud.content.flags import IMPLIES, canonical
from .schema.loader_room import RoomCurrent, RoomTeleport
from pachimud.character.compose import Composed
from pachimud.character.race.kinds import is_kind
from pachimud.hooks import ROOM_VIEWS

VOID_ROOM_ID = -1  # nessuna stanza; 0 e' un vnum come gli altri

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.config.schema.pachimud import PachimudConfig
    from pachimud.object.object import Object
    from pachimud.server.pachimud_server import PachimudServer
    from pachimud.server.player import Player

    from ..manager import ZoneManager
    from ..zone import Zone
    from .schema.loader_room import RoomProto


_OPPOSITE = {
    "north": "south",
    "south": "north",
    "east": "west",
    "west": "east",
    "up": "down",
    "down": "up",
    "northeast": "southwest",
    "southwest": "northeast",
    "northwest": "southeast",
    "southeast": "northwest",
}
log = getLogger(__name__)


@dataclasses.dataclass(slots=True)
class Room:
    vnum: int = 0
    zone_id: int = 0
    name: str = ""
    description: str = ""
    sector_type: SectorType = SectorType.INSIDE
    flags: list[str] = dataclasses.field(default_factory=list)
    heal_rate: int = 100
    mana_rate: int = 100
    climate: str | None = None
    clan_id: str | None = None
    owner: str | None = None
    area: str | None = None
    zone: "Zone | None" = None
    manager: ZoneManager = dataclasses.field(default=None)  # type: ignore[assignment]
    exits: dict[Direction, "Exit"] = dataclasses.field(default_factory=dict)
    extra_exits: dict[str, "Exit"] = dataclasses.field(default_factory=dict)
    """Uscite in direzioni che non stanno in `Direction` (le diagonali della wild), per nome."""
    extra_descriptions: list["RoomExtraDescription"] = dataclasses.field(default_factory=list)
    characters_present: list[Creature] = dataclasses.field(default_factory=list)
    objects_present: list["Object"] = dataclasses.field(default_factory=list)
    spec: str | None = None
    """La `spec_proc` della stanza (`pachimud.spec`)."""
    current: RoomCurrent | None = None
    teleport: RoomTeleport | None = None
    current_age: int = 0
    """Pulse passati dall'ultima spinta della corrente (`zone/flow.py`)."""
    teleport_age: int = 0
    """Pulse passati dall'ultimo teletrasporto."""
    teleport_wait: int = 0
    """Pulse da aspettare per il prossimo teletrasporto (con `random_time` cambia a ogni giro; 0 = da calcolare)."""
    triggers: list[Any] = dataclasses.field(default_factory=list)
    """I trigger della stanza (`Trigger`, vedi `docs/trigger.md`)."""
    trigger_vars: dict[str, str] = dataclasses.field(default_factory=dict)
    """Variabili di stato dei trigger (`mpset`), solo in memoria."""
    enabled: bool = True
    ext: dict[str, Any] = dataclasses.field(default_factory=dict)
    """Stato in piu' delle estensioni (la wild: `ext["wild"] = (blocco, x, y)` se la stanza e' una cella)."""

    def __repr__(self):
        return f"Room(vnum={self.vnum}, name={self.name}, zone_id={self.zone_id})"

    @property
    def srv(self) -> PachimudServer:
        """Il server (quello del manager della stanza)."""
        return self.manager.srv

    @property
    def rooms(self) -> dict[int, "Room"]:
        """Le stanze caricate (quelle del manager)."""
        return self.manager.rooms

    @property
    def cfg(self) -> PachimudConfig:
        """La configurazione del server (quella del manager)."""
        return self.manager.cfg

    @property
    def effective_climate(self) -> str:
        """Il clima della stanza, o quello della zona se la stanza non ne ha uno suo."""
        return self.climate or getattr(self.zone, "climate", None) or "temperate"

    def has_flag(self, flag: str) -> bool:
        """La stanza ha il flag `flag` (maiuscolo, con `_`; `-` e minuscole nei YAML valgono lo stesso)."""
        return room_has_flag(self, flag)

    @property
    def is_void(self) -> bool:
        """La stanza e' il vuoto (`VOID_ROOM_ID`)."""
        return self.vnum == VOID_ROOM_ID

    @classmethod
    def load_from_proto(cls, proto: "RoomProto") -> "Room":
        """Crea la stanza dal prototipo: flag (con quelli implicati), uscite e descrizioni extra."""
        self = cls(
            vnum=proto.vnum,
            name=proto.name,
            description=proto.description,
            sector_type=SectorType[proto.sector_type],
            enabled=proto.enabled,
            flags=[canonical("room", f) for f in proto.flags],
            heal_rate=proto.heal_rate,
            mana_rate=proto.mana_rate,
            climate=proto.climate,
            clan_id=proto.clan_id,
            owner=proto.owner,
            area=proto.area,
            triggers=list(proto.triggers),
            spec=proto.spec,
            current=proto.current,
            teleport=proto.teleport,
        )
        for implied in [f for flag in list(self.flags) for f in IMPLIES.get(canonical_flag(flag), ())]:  # `implies` di tables/flags.yaml (`SERVICE`)
            if not room_has_flag(self, implied):
                self.flags.append(implied)
        for direction, exit_proto in proto.exits.items():
            self.exits[Direction[direction]] = Exit(
                direction=Direction[direction],
                description=exit_proto.description,
                keywords=exit_proto.keywords,
                is_male=exit_proto.is_male,
                door_flag=DoorFlag[exit_proto.door_flag],
                is_open=exit_proto.is_open,
                is_locked=exit_proto.is_locked,
                key_vnum=exit_proto.key_vnum,
                target_vnum=exit_proto.target_vnum,
                open_cmd=exit_proto.open_cmd,
                climb=exit_proto.climb,
                room=self,
            )
        for extra_desc_proto in proto.extra_descriptions:
            self.extra_descriptions.append(
                RoomExtraDescription(
                    keywords=extra_desc_proto.keywords,
                    text=extra_desc_proto.text,
                )
            )
        return self

    def remove_character(self, player: Player) -> None:
        """Toglie dalla stanza il personaggio del giocatore, se c'e'."""
        character = player.character
        if character in self.characters_present:
            self.characters_present.remove(character)

    def _heading(self, critter: Creature, dark: bool, brief: bool) -> str:
        """Il nome della stanza, le righe che le estensioni (la wild) aggiungono dopo il nome e la descrizione; al buio solo l'avviso."""
        if dark:  # `look` al buio: solo l'avviso (e le creature, con l'infravisione)
            return critter.t("room.dark") + "\r\n"
        output = f"{{{self.cfg.room_name_color}}}{self.name}{{x}}\r\n"
        for view in list(ROOM_VIEWS.values()):  # le estensioni (la wild) aggiungono righe dopo il nome, es. la mappa con la X
            if lines := view(self, critter):
                output += "\r\n".join(lines) + "\r\n"
        if not brief:  # dopo un movimento solo il nome
            output += f"{{{self.cfg.room_description_color}}}{self.description}{{x}}\r\n"
        return output

    def _occupants(self, critter: Creature) -> str:
        """Le righe dei giocatori e dei mob che `critter` vede (i mob uguali raggruppati con il loro numero)."""
        from pachimud.character.character import Character  # in funzione: rompe un ciclo di import
        from pachimud.character.look import room_lines  # in funzione: rompe un ciclo di import
        from pachimud.mob.mob import Mob  # in funzione: rompe un ciclo di import

        mob_list = {
            k: list(v)
            for k, v in groupby(
                sorted(
                    [c for c in self.characters_present if isinstance(c, Mob) and can_see(critter, c) and c.ridden_by is None], key=lambda char: char.vnum
                ),
                key=lambda char: char.vnum,
            )
        }
        players = [c for c in self.characters_present if isinstance(c, Character) and can_see(critter, c)]
        output = ""
        for character in players:
            if character is not critter and character.ridden_by is None:  # chi e' in sella si vede con la sua cavalcatura
                output += "\r\n".join(room_lines(critter, character)) + "\r\n"
        for mobs in mob_list.values():
            output += "\r\n".join(room_lines(critter, mobs[0], len(mobs))) + "\r\n"
        return output

    def _object_lines(self, critter: Creature) -> str:
        """Gli oggetti a terra che `critter` vede, uno per riga (quelli uguali raggruppati con il loro numero)."""
        from pachimud.character.light import can_see_obj  # in funzione: rompe un ciclo di import
        from pachimud.character.look import object_marks  # in funzione: rompe un ciclo di import

        def same(obj: Object) -> tuple[int, str, str]:  # i cadaveri hanno tutti lo stesso vnum: contano anche i testi
            return obj.vnum, obj.short_description, obj.long_description

        output = ""
        for _, group in groupby(sorted((o for o in self.objects_present if can_see_obj(critter, o)), key=same), key=same):
            objs = list(group)
            obj = objs[0]
            short = text_for(critter, obj.short_description) + object_marks(critter, obj, False)
            if len(objs) > 1:
                output += critter.t("room.object.multiple", count=len(objs), short=short, long=obj.long_description) + "\r\n"
            else:
                output += critter.t("room.object.single", short=short, long=obj.long_description) + "\r\n"
        return output

    def show(self, critter: Creature, brief: bool = False, exits: bool = True) -> str:
        """Testo della stanza per `critter` (descrizione, oggetti, presenti, uscite); `brief` senza descrizione, `exits=False` senza
        uscite (`autouscite` spenta, dopo un movimento)."""
        from pachimud.character.light import is_dark  # in funzione: rompe un ciclo di import
        from pachimud.character.saving import is_immortal  # in funzione: rompe un ciclo di import

        if critter.is_affected("BLIND"):  # un cieco non vede la stanza (gli immortali non fanno eccezione)
            return critter.t("room.blind")
        dark = is_dark(self) and not is_immortal(critter)
        output = self._heading(critter, dark, brief) + self._occupants(critter) + self._sensed(critter)
        if dark:
            return output
        return output + self._object_lines(critter) + (self.show_exits(critter) if exits else "") + self._danger(critter)

    def _danger(self, critter: Creature) -> str:
        """Chi la ha sente un grande pericolo se una stanza vicina e' una trappola mortale (`DEATH`)."""
        if not critter.is_affected("DANGER_SENSE"):
            return ""
        for exit in self.exits.values():
            room = exit.target_room
            if room is not None and "DEATH" in {f.upper() for f in room.flags}:
                return "\r\n" + critter.t("room.danger_sense")
        return ""

    def _sensed(self, critter: Creature) -> str:
        """`SENSE_LIFE`: chi non si vede (nascosto, invisibile, al buio) si percepisce come forma di vita:
        una riga per ogni giocatore e per ogni gruppo di mob uguali (stesso prototipo, posizione, effetti e avversario);
        un gruppo di piu' mob dice "alcune forme di vita"."""
        from pachimud.character.saving import is_immortal  # in funzione: rompe un ciclo di import

        if not critter.is_affected("SENSE_LIFE"):
            return ""
        groups: dict[Any, int] = {}
        for c in self.characters_present:
            if c is critter or c.ridden_by is not None or is_immortal(c) or not (c.hidden or not can_see(critter, c)):
                continue
            key = (getattr(c, "vnum", 0), c.position, frozenset(c.affects), id(c.fighting)) if c.is_mob else id(c)
            groups[key] = groups.get(key, 0) + 1
        return "".join(critter.t("room.sense_life" if n == 1 else "room.sense_life_many") + "\r\n" for n in groups.values())

    def show_exits(self, critter: Creature) -> str:
        """Testo delle uscite per `critter`; le porte segrete chiuse non si vedono."""
        if not self.exits:
            return critter.t("room.no_exits")
        output = ""
        exits = []
        for exit in self.exits.values():
            room = exit.target_room
            if not room:
                log.warning(
                    "Stanza %s: l'uscita %s porta a %s, non caricata.",
                    self.vnum,
                    exit.direction.name,
                    exit.target_vnum,
                )
                continue
            closed = exit.door_flag != DoorFlag.NONE and not exit.is_open
            if closed and "secret" in (exit.keywords or "").lower().split():
                continue  # una porta segreta chiusa non si vede
            color = self.cfg.exits_colors and self.cfg.exits_colors.get(exit.direction.name.lower()) or "x"
            exits.append(
                [
                    f"{{{color}}}{critter.t('directions.' + exit.direction.name.lower())}{{x}}:",
                    f"{room.name if room else 'NOWHERE':>10}"
                    + (f" {critter.t('room.exit_closed')}" if closed else ""),
                ],
            )
        output += "\n".join([critter.t("room.exits"), tabulate(exits, tablefmt="plain")]) + "\r\n"
        return output

    def echo(
        self, key: str, exclude: Sequence[Creature] = (), include: Sequence[Creature] = (), actor: Creature | None = None,
        **params: Any,
    ):
        """Manda `key` a chi e' nella stanza, tradotto nella lingua di ciascun destinatario.

        Con `actor`, i parametri `player` e `sender` sono "qualcuno" per chi non lo vede.

        Un parametro `direction` e' il nome della direzione ("north"), tradotto per ciascun destinatario.

        Il testo si compone una volta per lingua e per nome con cui chi legge vede `actor` (`Composed`), non una volta per
        destinatario; resta per destinatario solo quando usa i dati di chi legge (`{sexend}`)."""
        composed = Composed()
        named = "player" in params or "sender" in params
        for obj in (c for c in self.characters_present if ((c not in exclude) or c in include) and getattr(c, "receives_messages", True)):
            seen = seen_as(obj, actor) if actor is not None and named and actor is not obj else None  # None: `actor` stesso, i parametri restano com'e'

            def build(obj: Creature = obj, seen: str | None = seen) -> str:
                """Traduce `key` per `obj`: direzione e, se serve, il nome con cui `obj` vede l'attore."""
                args = params
                if "direction" in params:
                    args = {**params, "direction": obj.t(f"directions.{params['direction']}")}
                if seen is not None:
                    args = {**args, **{k: seen for k in ("player", "sender") if k in args}}
                return obj.t(key, **args)

            text = composed.text(obj, key, seen, build)
            if actor is not None and getattr(obj, "is_mob", False):
                obj.tell_about(actor, text)
            else:
                obj.message(text)

    def sweep(self) -> None:
        """Rimuove tutti i personaggi che non hanno più una stanza valida."""
        for character in list(self.characters_present):
            if character.room is not self:
                self.characters_present.remove(character)

    def leave(self, critter: Creature, to_direction: str | None = None) -> None:
        """`critter` esce da questa stanza (verso `to_direction`, se si muove): avvisa chi resta e lui."""
        if critter not in self.characters_present:
            return
        self.characters_present.remove(critter)
        critter.room = None
        if to_direction:
            direction = to_direction.lower()
            if not critter.is_affected("SNEAK"):  # chi e' furtivo se ne va senza farsi sentire
                self.echo("commands.movement.move.room.left", player=critter.name, direction=direction)
            critter.message(
                critter.t(
                    "commands.movement.move.player.moved", direction=critter.t(f"directions.{direction}")
                )
            )
        elif not getattr(critter, "silent_move", False):  # `goto`/`transfer` annunciano da soli
            self.echo("commands.movement.move.room.disappears", player=critter.name)
            critter.message(critter.t("commands.movement.move.player.disappears"))

    def enter(self, critter: Creature, to_direction: str | None = None) -> Self | None:
        """`critter` entra in questa stanza (muovendosi verso `to_direction`, se arriva da un'altra).

        Ritorna la stanza, o `None` se c'era gia'. Chi si muove entra dal lato opposto."""
        self.sweep()
        if critter in self.characters_present:
            return None
        if not critter.room.is_void:
            critter.room.leave(critter, to_direction)
        critter.room = self  # lo aggiunge a `characters_present`
        from pachimud.character.light import put_out_underwater  # in funzione: rompe un ciclo di import

        if put_out_underwater(critter):
            critter.message(critter.t("tick.light_drowned"))
        if to_direction:
            came_from = _OPPOSITE[to_direction.lower()]
            if not critter.is_affected("SNEAK"):
                self.echo(
                    "commands.movement.move.room.entered",
                    exclude=[critter],
                    player=critter.name,
                    direction=came_from,
                )
        elif not getattr(critter, "silent_move", False):
            self.echo("commands.movement.move.room.appears", exclude=[critter], player=critter.name)
            critter.message(critter.t("commands.movement.move.player.appears"))
        return self


def is_outside(room: "Room") -> bool:
    """Non e' all'aperto una stanza `INDOORS` o di tipo `INSIDE`."""
    return "INDOORS" not in (f.upper() for f in room.flags) and room.sector_type != SectorType.INSIDE


def can_see(viewer: Creature, target: Creature) -> bool:
    """Un immortale vede tutto; chi e' cieco o chi si nasconde non si vede; la vista vera vede tutto; un
    invisibile lo vede solo chi ha `DETECT_INVIS` (mai un immortale invisibile); al buio vede solo chi ha l'infravisione."""
    from pachimud.character.light import is_dark, sees_in_dark  # in funzione: rompe un ciclo di import
    from pachimud.character.saving import is_immortal  # in funzione: rompe un ciclo di import

    from pachimud.character.saving import max_level  # in funzione: rompe un ciclo di import

    if viewer is not target and getattr(target, "invis_level", 0) > max_level(viewer):  # `invisible <livello>` di un immortale
        return False
    if viewer is target or is_immortal(viewer):
        return True
    if viewer.is_affected("BLIND") or target.hidden:
        return False
    if viewer.is_affected("TRUE_SIGHT"):
        return True
    if target.is_affected("INVISIBLE") and (is_immortal(target) or not viewer.is_affected("DETECT_INVIS")):
        return False
    if target.is_affected("ANIMAL_INVIS") and viewer.is_mob and is_kind(viewer, "animal") and not viewer.is_affected("DETECT_INVIS"):
        return False  # `invisibilita' agli animali`: solo loro non ti vedono
    return not (is_dark(viewer.room) or is_dark(target.room)) or sees_in_dark(viewer)


def seen_as(viewer: Creature, actor: Creature) -> str:
    """Il nome con cui `viewer` vede `actor`: "qualcuno" se non lo vede (buio, nascosto)."""
    if actor.room is None or viewer.room is None or can_see(viewer, actor):
        return actor.name
    return viewer.t("someone")


@dataclasses.dataclass(slots=True)
class Exit:
    direction: Direction = Direction.NORTH
    description: str | None = None
    keywords: str | None = None
    is_male: bool = False
    door_flag: DoorFlag = DoorFlag.NONE
    is_open: bool = False
    is_locked: bool = False
    key_vnum: int | None = None
    target_vnum: int | None = None
    open_cmd: str | None = None
    """Comando che apre e chiude questa porta (`pull`, `push`, ...): vuoto per `open`/`close`."""
    climb: bool = False
    """`EX_CLIMB`: l'uscita si scala con `climb`."""

    room: Room | None = None
    # target_room: Room | None = None

    @property
    def target_room(self) -> Room | None:
        """La stanza in cui porta l'uscita (`target_vnum`), o None se non esiste o la sua zona non e' caricata.

        Se nella stanza di partenza c'e' un giocatore la zona si carica qui: serve a mostrare l'uscita e ai controlli di chi la prende
        (`max_level` della zona, terreno, stanze mortali). Per i soli mob no, o il mondo si caricherebbe a catena."""
        if self.target_vnum is None or not self.room:
            return None
        target = self.room.rooms.get(self.target_vnum)
        if target is None and any(not c.is_mob for c in self.room.characters_present):
            target = self.room.manager.get(self.target_vnum)
            if target.is_void:
                return None
        return target

    def __repr__(self):
        return f"Exit(direction={self.direction}, target_vnum={self.target_vnum})"

    @property
    def door_name(self) -> str | None:
        """Prima parola delle keyword, usata nei messaggi; `None` se manca o e' "secret" (uscita nascosta)."""
        first = (self.keywords or "").split(" ", 1)[0]
        return None if first in ("", "secret") else first

    @property
    def is_secret(self) -> bool:
        """Passaggio segreto (keyword "secret"): da chiuso non si vede e si apre rivelandolo."""
        return "secret" in (self.keywords or "").lower().split()

    @property
    def is_closed(self) -> bool:
        """C'e' una porta e non e' aperta."""
        return self.door_flag != DoorFlag.NONE and not self.is_open

    @property
    def back(self) -> "Exit | None":
        """L'uscita dall'altra parte della porta, se torna in questa stanza."""
        other = self.target_room
        if other is None or self.room is None:
            return None
        back = other.exits.get(self.direction.opposite)
        return back if back is not None and back.target_vnum == self.room.vnum else None


@dataclasses.dataclass(slots=True, frozen=True)
class RoomExtraDescription:
    """Extra text shown when a player looks at a specific keyword in a room."""

    keywords: str = ""
    text: str = ""


VOID_ROOM: Room = Room(
    vnum=VOID_ROOM_ID,
    name="Void Room",
    description="This is the void room. Nothing exists here.",
)
