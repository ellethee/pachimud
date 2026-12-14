"""Controlli di `pachimud validate` sulle invasioni di zona (`docs/invasioni.md`).

Codici: `invasion-duplicate` (id gia' usato), `invasion-room-missing` (stanza d'ingresso inesistente), `invasion-room-zone` (avviso: la stanza
d'ingresso e' di un'altra zona), `invasion-mob-missing` (invasore senza prototipo), `invasion-reward-duplicate` (id del premio gia' usato),
`invasion-reward-object-missing` (oggetto del premio inesistente)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pachimud.content.validate import Report


def check_invasions(report: "Report", files: list[tuple[Any, Path, Any]], mobs: dict[int, Any], objects: dict[int, Any], rooms: dict[int, Any]) -> None:
    """Valida gli `invasion*.yaml` gia' letti (con la zona che li contiene) contro stanze, mob e oggetti."""
    from pachimud.content.validate import ERROR, WARNING, yaml_line  # in funzione: rompe un ciclo di import

    seen: dict[str, Path] = {}
    rewards: dict[str, Path] = {}
    for data, file, zone in files:
        for i, inv in enumerate(data.invasions):
            where = f"invasione {inv.id}"
            if inv.id in seen:
                report.add(ERROR, "invasion-duplicate", f"{where}: id gia' definito in {seen[inv.id]}", file, yaml_line(file, ("invasions", i, "id")))
            seen[inv.id] = file
            for j, vnum in enumerate(inv.entry_rooms):
                if vnum not in rooms:
                    report.add(ERROR, "invasion-room-missing", f"{where}: la stanza d'ingresso {vnum} non esiste", file, yaml_line(file, ("invasions", i, "entry_rooms", j)))
                elif not zone.bottom_vnum <= vnum <= zone.top_vnum:
                    report.add(WARNING, "invasion-room-zone", f"{where}: la stanza {vnum} non e' della zona '{zone.zone_id}' che si invade", file, yaml_line(file, ("invasions", i, "entry_rooms", j)))
            for j, vnum in enumerate(inv.siege_rooms):
                if vnum not in rooms:
                    report.add(ERROR, "invasion-room-missing", f"{where}: la stanza d'assedio {vnum} non esiste", file, yaml_line(file, ("invasions", i, "siege_rooms", j)))
            for j, kind in enumerate(inv.invaders):
                if kind.mob not in mobs:
                    report.add(ERROR, "invasion-mob-missing", f"{where}: l'invasore {kind.mob} non ha un prototipo", file, yaml_line(file, ("invasions", i, "invaders", j, "mob")))
        for i, reward in enumerate(data.rewards):
            if reward.id in rewards:
                report.add(ERROR, "invasion-reward-duplicate", f"premio {reward.id}: id gia' definito in {rewards[reward.id]}", file, yaml_line(file, ("rewards", i, "id")))
            rewards[reward.id] = file
            if reward.object not in objects:
                report.add(ERROR, "invasion-reward-object-missing", f"premio {reward.id}: l'oggetto {reward.object} non esiste", file, yaml_line(file, ("rewards", i, "object")))
