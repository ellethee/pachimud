"""Il riepilogo per zona di `pachimud validate --report`: quante stanze, mob, oggetti, porte e passaggi segreti, e i mob per livello."""

from __future__ import annotations

from typing import Any

from pachimud.config.presentation import presentation

Store = dict[int, Any]
"""vnum -> (zona, file, indice, prototipo), come costruito da `_check_zones`."""


def build_summary(rooms: Store, mobs: Store, objects: Store) -> dict[str, dict[str, Any]]:
    """Per ogni zona (`zone_id`): conteggi di stanze, porte, passaggi segreti, mob, oggetti e mob per fascia di livello."""
    out: dict[str, dict[str, Any]] = {}
    bands = presentation.report.level_bands

    def zone(model: Any) -> dict[str, Any]:
        return out.setdefault(model.zone_id, {"rooms": 0, "doors": 0, "secret": 0, "mobs": 0, "objects": 0, "levels": {}})

    for _vnum, (z, _f, _i, room) in rooms.items():
        row = zone(z)
        row["rooms"] += 1
        for ex in room.exits.values():
            row["doors"] += ex.door_flag != "NONE"
            row["secret"] += "secret" in (ex.keywords or "").lower().split()
    for _vnum, (z, _f, _i, mob) in mobs.items():
        row = zone(z)
        row["mobs"] += 1
        band = next((f"{a}-{b}" for a, b in bands if a <= mob.level <= b), f">{bands[-1][1]}")
        row["levels"][band] = row["levels"].get(band, 0) + 1
    for _vnum, (z, _f, _i, _obj) in objects.items():
        zone(z)["objects"] += 1
    return out


def format_summary(summary: dict[str, dict[str, Any]]) -> str:
    """Il riepilogo come testo, una riga per zona."""
    lines = ["Riepilogo per zona:"]
    for zone_id, row in sorted(summary.items()):
        levels = ", ".join(f"{band}: {n}" for band, n in row["levels"].items()) or "-"
        lines.append(f"  {zone_id}: {row['rooms']} stanze, {row['doors']} porte, {row['secret']} passaggi segreti, {row['mobs']} mob ({levels}), {row['objects']} oggetti")
    return "\n".join(lines)
