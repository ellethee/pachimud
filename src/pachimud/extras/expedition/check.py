"""Controlli di `pachimud validate` sulle spedizioni (`expedition*.yaml`, `docs/spedizioni-di-clan.md`).

Codici: `expedition-duplicate` (errore, identificatore gia' usato), `expedition-room-missing` (errore, una stanza non esiste)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pachimud.content.validate import Report


def check_expeditions(report: "Report", files: list[tuple[Any, Path, Any]], mobs: Any, objects: Any, rooms: Any) -> None:
    """Valida gli `expedition*.yaml` gia' letti contro le stanze del contenuto."""
    from pachimud.content.validate import ERROR, yaml_line  # in funzione: rompe un ciclo di import

    seen: dict[str, Path] = {}
    for data, file, _zone in files:
        for i, exp in enumerate(data.expeditions):
            where, at = f"spedizione '{exp.id}'", lambda *key, i=i: yaml_line(file, ("expeditions", i, *key))  # noqa: E731
            if exp.id in seen:
                report.add(ERROR, "expedition-duplicate", f"{where}: identificatore gia' usato in {seen[exp.id]}", file, at("id"))
            seen[exp.id] = file
            for key, vnum in (("room", exp.room), *(("rooms", v) for v in exp.rooms)):
                if vnum not in rooms:
                    report.add(ERROR, "expedition-room-missing", f"{where}: la stanza {vnum} non esiste", file, at(key))
