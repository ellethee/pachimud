"""Controlli di coerenza delle zone di `pachimud validate`: uscite, porte, raggiungibilita', contenuti mai caricati, limiti dei reset.

Sono avvisi (`exit-one-way`, `room-unreachable`, `door-state-mismatch`, `door-no-keywords`, `mob-never-loaded`, `object-never-loaded`,
`reset-max-low`, e `exit-target-out-of-zone` solo con `strict`). Il lint di stile li chiede
come controlli da fare prima di consegnare un'area.
"""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pachimud.zone.room.enums import Direction
from pachimud.command.explore_skills import FOUND_FOOD, FOUND_WATER
from pachimud.object import object as object_module
from pachimud.skill.conjuring import ELEMENTALS, GOLEM_VNUM, ZOMBIE_VNUM

if TYPE_CHECKING:
    from .validate import Report

WARNING = "warning"
Store = dict[int, Any]
"""vnum -> (zona, file, indice, prototipo), come costruito da `_check_zones`."""


def _opposite(direction: str) -> str:
    """Il nome della direzione opposta (`NORTH` -> `SOUTH`)."""
    return Direction[direction].opposite.name


def check_exits(report: Report, rooms: Store, strict: bool = False) -> None:
    """Uscite a senso unico, porte incoerenti tra i due lati, porte senza parole chiave; uscite verso altre zone (solo con `strict`).

    Le uscite verso un'altra zona non si controllano per il ritorno: i collegamenti tra zone sono spesso a senso unico di proposito."""
    from .validate import yaml_line  # in funzione: rompe un ciclo di import

    for vnum, (zone, file, i, room) in rooms.items():
        for direction, ex in room.exits.items():
            at = lambda *key: yaml_line(file, ("rooms", i, "exits", direction.lower(), *key))  # noqa: E731
            door = ex.door_flag != "NONE"
            secret = "secret" in (ex.keywords or "").lower().split()
            if door and not (ex.keywords or "").strip():
                report.add(WARNING, "door-no-keywords", f"stanza {vnum}, uscita {direction.lower()}: una porta senza parole chiave si apre con qualunque parola (consigliato: porta)", file, at("keywords"))
            target = rooms.get(ex.target_vnum) if ex.target_vnum is not None else None
            if target is None:
                continue
            if target[0].zone_id != zone.zone_id:
                if strict:
                    report.add(WARNING, "exit-target-out-of-zone", f"stanza {vnum}, uscita {direction.lower()}: porta alla zona '{target[0].zone_id}' (stanza {ex.target_vnum})", file, at("target_vnum"))
                continue
            back = target[3].exits.get(_opposite(direction))
            if back is not None and back.target_vnum == vnum:
                if vnum < ex.target_vnum:  # type: ignore[operator]  # ogni coppia una sola volta
                    _check_pair(report, vnum, direction.lower(), ex, ex.target_vnum, back, file, at)  # type: ignore[arg-type]
            elif not any(b.target_vnum == vnum for b in target[3].exits.values()):
                note = " (uscita nascosta)" if secret else ""
                report.add(WARNING, "exit-one-way", f"stanza {vnum}, uscita {direction.lower()}: la stanza {ex.target_vnum} non ha nessuna uscita che torna qui{note}", file, at("target_vnum"))


def _check_pair(report: Report, vnum: int, direction: str, ex: Any, other: int, back: Any, file: Path, at: Any) -> None:
    """Le due facce di una porta: o hanno entrambe la porta o nessuna, e le parole chiave hanno qualcosa in comune."""
    here, there = ex.door_flag != "NONE", back.door_flag != "NONE"
    if here != there:
        report.add(WARNING, "door-state-mismatch", f"stanza {vnum}, uscita {direction}: ha {'una porta' if here else 'nessuna porta'} ma la stanza {other} {'non ce l\'ha' if here else 'ce l\'ha'} dal suo lato", file, at("door_flag"))
    elif here and (ex.keywords or "").strip() and (back.keywords or "").strip():
        if not set(ex.keywords.lower().split()) & set(back.keywords.lower().split()):
            report.add(WARNING, "door-state-mismatch", f"stanza {vnum}, uscita {direction}: le parole chiave della porta ('{ex.keywords}') non hanno nulla in comune con quelle dell'altro lato ('{back.keywords}', stanza {other})", file, at("keywords"))


def check_reachability(report: Report, rooms: Store, start_room: int | None = None) -> None:
    """Le stanze di ogni zona che non si raggiungono (ne' dall'esterno ne' dalle altre stanze della zona).

    Gli ingressi di una zona sono le sue stanze con un'uscita che arriva da un'altra zona e la stanza di partenza; se non ce n'e'
    nessuno vale la stanza col vnum piu' basso. Portali, teleport e comandi non contano: una stanza raggiungibile solo cosi' e' segnalata."""
    from .validate import yaml_line  # in funzione: rompe un ciclo di import

    by_zone: dict[str, set[int]] = {}
    for vnum, (zone, _file, _i, _room) in rooms.items():
        by_zone.setdefault(zone.zone_id, set()).add(vnum)
    for zone_id, members in by_zone.items():
        entries = {
            t for v, (z, _f, _i, room) in rooms.items() if z.zone_id != zone_id for ex in room.exits.values()
            if (t := ex.target_vnum) in members
        }  # fmt: skip
        if start_room in members:
            entries.add(start_room)  # type: ignore[arg-type]
        queue = deque(entries or {min(members)})
        seen = set(queue)
        while queue:
            for ex in rooms[queue.popleft()][3].exits.values():
                if ex.target_vnum in members and ex.target_vnum not in seen:
                    seen.add(ex.target_vnum)  # type: ignore[arg-type]
                    queue.append(ex.target_vnum)  # type: ignore[arg-type]
        for vnum in sorted(members - seen):
            _zone, file, i, _room = rooms[vnum]
            if "TRANSPORT" in {f.upper() for f in _room.flags}:
                continue  # il mezzo di una linea si raggiunge con `enter`, non da un'uscita
            report.add(WARNING, "room-unreachable", f"stanza {vnum} della zona '{zone_id}': nessuna uscita ci porta (portali e teleport non contano)", file, yaml_line(file, ("rooms", i, "vnum")))


def _contents(items: Any) -> set[int]:
    """I vnum di un elenco di oggetti di reset, contenuti compresi."""
    found: set[int] = set()
    for item in items:
        found.add(item.obj_vnum)
        found |= _contents(item.contains)
    return found


def _loaded_by_code(skills: dict[str, Any], forms: list[dict[str, Any]]) -> tuple[set[int], set[int]]:
    """I vnum di mob e oggetti che il codice o le skill caricano senza passare dai reset: (mob, oggetti)."""

    mobs = {m for m, _ in ELEMENTALS.values()} | {GOLEM_VNUM, ZOMBIE_VNUM}
    objects = {s for _, s in ELEMENTALS.values()} | {FOUND_FOOD, FOUND_WATER}
    objects |= {v for name, v in vars(object_module).items() if name.endswith("_VNUM") and isinstance(v, int)}
    for skill in skills.values():
        for effect in skill.effects:
            if effect.get("type") == "summon":
                mobs |= set(effect.get("mobs") or []) | {v for _, v in effect.get("by_level") or []}
                if "mob_range" in effect:
                    mobs |= set(range(effect["mob_range"][0], effect["mob_range"][1] + 1))
    mobs |= {f["vnum"] for f in forms if isinstance(f.get("vnum"), int)}
    return mobs, objects


def check_loaded(report: Report, mobs: Store, objects: Store, resets: list[tuple[Any, Path]], skills: dict[str, Any], forms: list[dict[str, Any]]) -> None:
    """Mob e oggetti delle zone che si caricano ma che nessun reset, negozio, skill o codice mette mai nel mondo."""
    from .validate import yaml_line  # in funzione: rompe un ciclo di import

    loaded_mobs, loaded_objects = _loaded_by_code(skills, forms)
    for data, _file in resets:
        for r in data.resets.mobs:
            loaded_mobs.add(r.mob_vnum)
            loaded_objects |= _contents(r.inventory)
        for r in data.resets.objects:
            loaded_objects.add(r.obj_vnum)
            loaded_objects |= _contents(r.contains)
    for _vnum, (_zone, _file, _i, mob) in mobs.items():
        if mob.shop is not None:
            loaded_objects |= set(mob.shop.produces)
        if mob.stable is not None:
            loaded_mobs |= {m.mob for m in mob.stable.mounts}  # le cavalcature in vendita nascono quando si chiamano
    for vnum, (zone, file, i, _mob) in mobs.items():
        if not zone.prototypes_only and vnum not in loaded_mobs:
            report.add(WARNING, "mob-never-loaded", f"mob {vnum}: nessun reset, evocazione o forma lo carica mai", file, yaml_line(file, ("mobs", i, "vnum")))
    for vnum, (zone, file, i, _obj) in objects.items():
        if not zone.prototypes_only and vnum not in loaded_objects:
            report.add(WARNING, "object-never-loaded", f"oggetto {vnum}: nessun reset, negozio o codice lo carica mai", file, yaml_line(file, ("objects", i, "vnum")))


def check_reset_limits(report: Report, resets: list[tuple[Any, Path]]) -> None:
    """Un mob o un oggetto messo da piu' reset del suo `max_existing` (in tutto il mondo): i reset in piu' non partono mai.

    `max_existing` e' il tetto di copie nel mondo e ogni reset ne aggiunge una (`ZoneManager`): `0` o assente = nessun tetto."""
    from .validate import yaml_line  # in funzione: rompe un ciclo di import

    mob_lines: dict[int, list[tuple[Path, int, int]]] = {}
    obj_lines: dict[int, list[tuple[Path, int, int]]] = {}
    for data, file in resets:
        for i, r in enumerate(data.resets.mobs):
            mob_lines.setdefault(r.mob_vnum, []).append((file, i, r.max_existing))
        for i, r in enumerate(data.resets.objects):
            obj_lines.setdefault(r.obj_vnum, []).append((file, i, r.max_existing or 0))
    for kind, label, table in (("mobs", "mob", mob_lines), ("objects", "oggetto", obj_lines)):
        for vnum, lines in table.items():
            for file, i, cap in lines:
                if cap and cap < len(lines):
                    report.add(WARNING, "reset-max-low", f"{label} {vnum}: {len(lines)} reset lo mettono ma max_existing e' {cap}: gli ultimi non partono mai", file, yaml_line(file, ("resets", kind, i, "max_existing")))
                    break
