"""Controlli di `pachimud validate` sulle arene (`joust*.yaml`, `docs/giostre.md`).

Codici: `arena-duplicate` (errore, identificatore gia' usato), `arena-room-missing` (errore, una stanza di partenza non esiste),
`arena-same-room` (errore, le due squadre partirebbero dalla stessa stanza)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pachimud.content.validate import Report


def check_arenas(report: "Report", files: list[tuple[Any, Path, Any]], mobs: Any, objects: Any, rooms: Any) -> None:
    """Valida i `joust*.yaml` gia' letti contro le stanze del contenuto."""
    from pachimud.content.validate import ERROR, yaml_line  # in funzione: rompe un ciclo di import

    seen: dict[str, Path] = {}
    for data, file, _zone in files:
        for i, arena in enumerate(data.arenas):
            where, at = f"arena '{arena.id}'", lambda *key, i=i: yaml_line(file, ("arenas", i, *key))  # noqa: E731
            if arena.id in seen:
                report.add(ERROR, "arena-duplicate", f"{where}: identificatore gia' usato in {seen[arena.id]}", file, at("id"))
            seen[arena.id] = file
            for key in ("room_a", "room_b"):
                if getattr(arena, key) not in rooms:
                    report.add(ERROR, "arena-room-missing", f"{where}: la stanza {getattr(arena, key)} non esiste", file, at(key))
            if arena.room_a == arena.room_b:
                report.add(ERROR, "arena-same-room", f"{where}: le due squadre partono dalla stessa stanza", file, at("room_b"))
