"""Comandi `livectl` v1 di pachimud. Girano nel loop asyncio del gioco: ogni comando e' atomico."""

import time
from logging import getLogger
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from pachimud.content.reload import KINDS, ReloadError, reload_content, zone_issues
from pachimud.content.validate import validate_content
from pachimud.messages import boards
from pachimud.server.metrics import snapshot
from pachimud.zone.zone import Zone

from .protocol import Err, check_keys, get_bool, get_int, get_str
from pachimud.server.tick import BUDGET_MS

if TYPE_CHECKING:
    from pachimud.server.pachimud_server import PachimudServer

PLAYER_FIELDS = (
    "level", "gold", "bankGold", "exp", "hit", "maxHit", "mana", "maxMana", "alignment",
    "roomVnum", "position", "str", "dex", "con", "int", "wis", "chr", "hunger", "thirst",
)  # fmt: skip
log = getLogger(__name__)
READ = "read"
WRITE = "write"


class Commands:
    """Tabella dei comandi: nome -> (classe, funzione, campi dichiarati)."""

    def __init__(self, srv: "PachimudServer", get_pulse: Callable[[], int]) -> None:
        self.srv = srv
        self.get_pulse = get_pulse
        self.started_at = int(time.time())
        self.table: dict[str, tuple[str, Callable[[dict[str, Any]], Any], tuple[str, ...] | None]] = {
            "ping": (READ, self.ping, None),
            "info": (READ, self.info, None),
            "perf.stats": (READ, self.perf_stats, None),
            "who": (READ, self.who, None),
            "player.get": (READ, self.player_get, PLAYER_FIELDS),
            "zone.list": (READ, self.zone_list, None),
            "instances.list": (READ, self.instances_list, None),
            "zone.reset": (WRITE, self.zone_reset, None),
            "zone.reload": (WRITE, self.zone_reload, None),
            "content.validate": (READ, self.content_validate, ("strict",)),
            "content.reload": (WRITE, self.content_reload, ("kind",)),
            "board.list": (READ, self.board_list, None),
            "board.delete": (WRITE, self.board_delete, ("board_id", "id")),
            "board.clear": (WRITE, self.board_clear, ("board_id",)),
        }

    def describe(self, allow_write: bool) -> dict[str, Any]:
        """Elenco `commands` per l'`hello`: solo i comandi attivi."""
        out: dict[str, Any] = {}
        for name, (klass, _, fields) in self.table.items():
            if klass == WRITE and not allow_write:
                continue
            out[name] = {"class": klass} | ({"fields": list(fields)} if fields else {})
        return out

    # ---- lettura ----

    def ping(self, p: dict[str, Any]) -> Any:
        """Risponde con `pong` e l'ora corrente in secondi, per vedere se il server risponde."""
        check_keys(p)
        return {"pong": True, "time": int(time.time())}

    def info(self, p: dict[str, Any]) -> Any:
        """Stato del server: versione, avvio e uptime, tick, giocatori, zone e prototipi caricati."""
        check_keys(p)
        srv, now = self.srv, int(time.time())
        return {
            "mud": {"kind": "pachimud", "name": srv.cfg.server_name, "version": srv.version},
            "started_at": self.started_at,
            "now": now,
            "uptime_s": now - self.started_at,
            "pulse": self.get_pulse(),
            "ticks": self.get_pulse(),
            "players": {"playing": len(self.players()), "linkdead": len(srv.linkdead), "connecting": srv.connecting},
            "world": {
                "zones": len(self.zones),
                "mob_protos": len(srv.mob_manager.mobs_protos),
                "obj_protos": len(srv.object_manager.objects_protos),
            },
        }

    def perf_stats(self, p: dict[str, Any]) -> Any:
        """Le durate dei pulse del Ticker (`Ticker.timings`: per handler, `pulse`, `lag`, `save_round`), il budget in ms, quanti
        giocatori, mob e oggetti ci sono nel mondo e le metriche del server (`metrics`, come la riga `Metriche:` del log); con
        `reset: true` dopo la lettura si azzerano le durate (solo quelle: i contatori restano dall'avvio), per misurare una fase alla volta."""

        check_keys(p, optional=("reset",))
        ticker = getattr(self.srv, "ticker", None)
        timings = ticker.timings if ticker is not None else {}
        out = {"pulse": self.get_pulse(), "budget_ms": BUDGET_MS, "timings": {name: t.summary() for name, t in sorted(timings.items())},
               "world": {"players": len(self.players()), "mobs": len(self.srv.mobs), "objects": len(self.srv.objects)},
               "metrics": snapshot(self.srv)}
        if get_bool(p, "reset", False):
            timings.clear()
        return out

    @property
    def zones(self) -> dict[int, Zone]:
        """Zone note (le carica dai file la prima volta)."""
        if not self.srv.zone_manager.zones:
            self.srv.zone_manager.load_zones()
        return self.srv.zone_manager.zones

    def players(self) -> list[Any]:
        """Personaggi dei giocatori connessi e in gioco."""
        return [
            c
            for pl in list(self.srv.pcs.values())
            if (c := getattr(pl, "character", None)) is not None
        ]

    def _zone_of(self, room_vnum: int) -> Zone | None:
        room = self.srv.zone_manager.rooms.get(room_vnum)
        return room.zone if room else None

    def who(self, p: dict[str, Any]) -> Any:
        """Elenca i giocatori in gioco il cui nome inizia per `prefix`, fino a `limit`, con zona e livello."""
        check_keys(p, optional=("prefix", "limit", "linkdead"))
        limit = get_int(p, "limit", 1, 200, 100)
        get_bool(p, "linkdead", True)
        prefix = get_str(p, "prefix").lower() if "prefix" in p else ""
        found = [c for c in self.players() if c.name.lower().startswith(prefix)]
        out = []
        for c in found[:limit]:
            zone = self._zone_of(c.current_room_vnum)
            out.append(
                {
                    "name": c.name,
                    "state": "playing",
                    "level": c.level,
                    "levels": {c.class_id: c.level} if c.class_id else {},
                    "race": c.race_id,
                    "sex": int(c.sex),
                    "room": c.current_room_vnum,
                    "zone": zone.vnum if zone else None,
                    "position": int(c.position),
                    "fighting": c.is_fighting,
                    "idle": 0,
                    "immortal": False,
                    "invisible": 0,
                }
            )
        return {"players": out, "count": len(out), "truncated": len(found) > limit}

    def _find_player(self, name: str) -> Any:
        for c in self.players():
            if c.name.lower() == name.lower():
                return c
        raise Err("not_found", "giocatore non connesso", what="player")

    def player_get(self, p: dict[str, Any]) -> Any:
        """Campi di un giocatore in gioco, per nome: livello, oro, esperienza, punti vita e mana, allineamento, stanza, attributi, fame, sete."""
        check_keys(p, required=("name",))
        c = self._find_player(get_str(p, "name"))
        fields = {
            "level": c.level, "gold": c.gold, "bankGold": c.bank_gold, "exp": c.experience,
            "hit": c.hit_points_current, "maxHit": c.hit_points_max,
            "mana": c.mana_current, "maxMana": c.mana_max, "alignment": c.alignment,
            "roomVnum": c.current_room_vnum, "position": int(c.position),
            "str": c.strength, "dex": c.dexterity, "con": c.constitution,
            "int": c.intelligence, "wis": c.wisdom, "chr": c.charisma,
            "hunger": c.hunger, "thirst": c.thirst,
        }  # fmt: skip
        return {"name": c.name, "state": "playing", "fields": fields}

    def zone_list(self, p: dict[str, Any]) -> Any:
        """Elenca le zone ordinate per vnum, con limiti, modalita' di reset e se sono gia' caricate."""
        check_keys(p)
        return {
            "zones": [
                {
                    "index": z.vnum, "num": z.vnum, "name": z.name,
                    "bottom": z.bottom_vnum, "top": z.top_vnum,
                    "lifespan": z.lifespan_minutes, "age": 0,
                    "reset_mode": z.reset_mode.name, "started": bool(z.rooms),
                }
                for z in sorted(self.zones.values(), key=lambda z: z.vnum)
            ]
        }  # fmt: skip

    def instances_list(self, p: dict[str, Any]) -> Any:
        """Mob e oggetti istanziati per una sola chiave (stanza, mob, oggetto, zona), fino a `limit`."""
        check_keys(p, optional=("roomVnum", "mobVnum", "objVnum", "zoneVnum", "limit"))
        keys = [k for k in ("roomVnum", "mobVnum", "objVnum", "zoneVnum") if k in p]
        if len(keys) != 1:
            raise Err("bad_params", "serve uno solo tra roomVnum, mobVnum, objVnum, zoneVnum")
        limit = get_int(p, "limit", 1, 200, 100)
        vnum = get_int(p, keys[0], 0, 2**31 - 1)
        rows: list[dict[str, Any]] = []
        if keys[0] == "zoneVnum":
            zone = self._zone(vnum)
            rows = [
                {"instanceId": m.instance_id, "kind": "mob", "vnum": m.vnum, "roomVnum": m.current_room_vnum}
                for m in zone.mobs.values()
            ] + [
                {"instanceId": o.instance_id, "kind": "obj", "vnum": o.vnum, "roomVnum": room.vnum}
                for room in zone.rooms.values()
                for o in room.objects_present
            ]
        elif keys[0] == "objVnum":
            for room in self.srv.zone_manager.rooms.values():
                rows += [
                    {"instanceId": o.instance_id, "kind": "obj", "vnum": o.vnum, "roomVnum": room.vnum}
                    for o in room.objects_present
                    if o.vnum == vnum
                ]
        else:
            for m in self.srv.mob_manager.mobs.values():
                if (keys[0] == "mobVnum" and m.vnum == vnum) or (
                    keys[0] == "roomVnum" and m.current_room_vnum == vnum
                ):
                    rows.append(
                        {"instanceId": m.instance_id, "kind": "mob", "vnum": m.vnum, "roomVnum": m.current_room_vnum}
                    )
            if keys[0] == "roomVnum" and (room := self.srv.zone_manager.rooms.get(vnum)):
                rows += [
                    {"instanceId": o.instance_id, "kind": "obj", "vnum": o.vnum, "roomVnum": vnum}
                    for o in room.objects_present
                ]
        return {"instances": rows[:limit], "count": min(len(rows), limit), "truncated": len(rows) > limit}

    # ---- scrittura ----

    def _zone(self, vnum: int) -> Zone:
        if vnum not in self.zones:
            raise Err("not_found", "zona inesistente", what="zone")
        return self.zones[vnum]

    def zone_reset(self, p: dict[str, Any]) -> Any:
        """Reset di una zona (per `zone` o `room`); con `only_if_empty` salta le zone con giocatori dentro."""
        check_keys(p, optional=("zone", "room", "only_if_empty"))
        if ("zone" in p) == ("room" in p):
            raise Err("bad_params", "serve uno solo tra zone e room")
        only_if_empty = get_bool(p, "only_if_empty", False)
        if "zone" in p:
            zone = self._zone(get_int(p, "zone", 0, 2**31 - 1))
        else:
            vnum = get_int(p, "room", 0, 2**31 - 1)
            zone = next((z for z in self.zones.values() if z.bottom_vnum <= vnum <= z.top_vnum), None)
            if zone is None:
                raise Err("not_found", "stanza inesistente", what="room")
        if not zone.rooms:  # zona non ancora caricata: il caricamento fa gia' il reset
            self.srv.zone_manager.load_zone(zone)
            return {"zone": zone.vnum, "name": zone.name, "executed": True}
        if only_if_empty and any(r.characters_present and any(not c.is_mob for c in r.characters_present) for r in zone.rooms.values()):
            return {"zone": zone.vnum, "name": zone.name, "executed": False}
        self.srv.zone_manager.reset_zone(zone)
        return {"zone": zone.vnum, "name": zone.name, "executed": True}

    def zone_reload(self, p: dict[str, Any]) -> Any:
        """Rilegge dai file la zona `vnum` (o la carica se manca); con file non validi resta com'era."""
        check_keys(p, required=("vnum",))
        zone = self._zone(get_int(p, "vnum", 0, 2**31 - 1))
        try:
            if not zone.rooms:
                self.srv.zone_manager.load_zone(zone)
            else:
                self.srv.zone_manager.reload_zone(zone)
        except Exception as e:
            log.warning("livectl: zone.reload %s fallito: %s", zone.vnum, e)
            raise Err("reload_failed", "file della zona non valido: zona rimasta com'era", zone=zone.vnum, errors=zone_issues(self.srv, zone, e)) from e
        return {
            "zone": zone.vnum, "name": zone.name, "reloaded": True,
            "rooms": len(zone.rooms), "mobs": len(zone.mobs), "objects": len(zone.objects),
        }  # fmt: skip

    def content_validate(self, p: dict[str, Any]) -> Any:
        """Come `pachimud validate --json` sulle cartelle di contenuti del server in esecuzione (legge solo i file)."""
        check_keys(p, optional=("strict",))
        strict = get_bool(p, "strict", False)
        cfg = self.srv.cfg
        report = validate_content(cfg.definition_roots, cfg.default_language, list(cfg.extensions), cfg.start_room, inert=strict, options=cfg.content_validate,
                                 triggers=cfg.triggers)
        return report.to_dict() | {"ok": report.ok(strict)}

    def content_reload(self, p: dict[str, Any]) -> Any:
        """Ricarica a caldo razze, classi, skill, tabelle, social, comandi (`definitions/commands`), cataloghi o il codice delle estensioni (`kind`; `all` senza il codice); tutto o niente."""
        check_keys(p, required=("kind",))
        kind = get_str(p, "kind")
        if kind != "all" and kind not in KINDS:
            raise Err("bad_params", "kind sconosciuto", field="kind", allowed=[*KINDS, "all"])
        try:
            reloaded = reload_content(self.srv, kind)
        except ReloadError as e:
            log.warning("livectl: content.reload %s fallito: %s", kind, e)
            raise Err("reload_failed", "contenuti non validi: nulla e' cambiato", kind=kind, errors=e.issues) from e
        return {"ok": True, "kind": kind, "reloaded": reloaded, "errors": []}

    # ---- bacheche (copia in memoria + DB: l'editor non deve scrivere sul DB da solo) ----

    def board_list(self, p: dict[str, Any]) -> Any:
        """Le bacheche gia' caricate dal gioco con il numero di messaggi (`[]` finche' nessuno ne ha aperta una)."""
        check_keys(p)
        return boards.store(self.srv).counts()

    async def board_delete(self, p: dict[str, Any]) -> Any:
        """Cancella un messaggio per id riga del DB (non per posizione), dal DB e dalla copia in memoria."""
        check_keys(p, required=("board_id", "id"))
        board_id, row_id = get_str(p, "board_id"), get_int(p, "id", 1, 2**63 - 1)
        if (remaining := await boards.store(self.srv).delete_id(self.srv, board_id, row_id)) is None:
            raise Err("not_found", "messaggio inesistente", board_id=board_id, id=row_id)
        return {"ok": True, "board_id": board_id, "id": row_id, "remaining": remaining}

    async def board_clear(self, p: dict[str, Any]) -> Any:
        """Svuota una bacheca nel DB e in memoria."""
        check_keys(p, required=("board_id",))
        board_id = get_str(p, "board_id")
        return {"ok": True, "board_id": board_id, "removed": await boards.store(self.srv).clear(self.srv, board_id)}
