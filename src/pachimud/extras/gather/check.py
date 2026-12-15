"""Controlli di `pachimud validate` sui giacimenti (`gather*.yaml`, `docs/raccolta.md`).

Codici: `deposit-duplicate` (errore, identificatore gia' usato), `deposit-room-missing` (errore, una stanza non esiste),
`deposit-object-missing` (errore, una materia prima non ha prototipo)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pachimud.content.validate import Report


def check_deposits(report: "Report", files: list[tuple[Any, Path, Any]], mobs: Any, objects: Any, rooms: Any) -> None:
    """Valida i `gather*.yaml` gia' letti contro stanze e oggetti del contenuto."""
    from pachimud.content.validate import ERROR, yaml_line  # in funzione: rompe un ciclo di import

    seen: dict[str, Path] = {}
    for data, file, _zone in files:
        for i, dep in enumerate(data.deposits):
            where = f"giacimento '{dep.id}'"
            if dep.id in seen:
                report.add(ERROR, "deposit-duplicate", f"{where}: identificatore gia' usato in {seen[dep.id]}", file, yaml_line(file, ("deposits", i, "id")))
            seen[dep.id] = file
            for vnum in dep.rooms:
                if vnum not in rooms:
                    report.add(ERROR, "deposit-room-missing", f"{where}: la stanza {vnum} non esiste", file, yaml_line(file, ("deposits", i, "rooms")))
            for y in dep.yields:
                if y.vnum not in objects:
                    report.add(ERROR, "deposit-object-missing", f"{where}: l'oggetto {y.vnum} non esiste", file, yaml_line(file, ("deposits", i, "yields")))
