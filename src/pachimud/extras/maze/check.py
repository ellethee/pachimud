"""Controlli di `pachimud validate` sui labirinti (`mazes*.yaml`, `docs/labirinti.md`).

Codici: `maze-duplicate` (errore, identificatore gia' usato), `maze-flag-unknown` (errore), `maze-mob-missing`, `maze-object-missing` (errori, il prototipo non esiste),
`maze-exit-missing` (errore, la stanza d'uscita non esiste), `maze-big` (avviso, piu' di 1000 celle)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from pachimud.content.flags import lookup

if TYPE_CHECKING:
    from pachimud.content.validate import Report


def check_maze(report: "Report", files: list[tuple[Any, Path, Any]], mobs: Any, objects: Any, rooms: Any) -> None:
    """Valida i `mazes*.yaml` gia' letti contro mob, oggetti e stanze del contenuto."""
    from pachimud.content.validate import ERROR, WARNING, yaml_line  # in funzione: rompe un ciclo di import

    seen: dict[str, Path] = {}
    for data, file, _zone in files:
        for i, model in enumerate(data.mazes):
            where, at = f"labirinto '{model.id}'", lambda *key, i=i: yaml_line(file, ("mazes", i, *key))  # noqa: E731
            if model.id in seen:
                report.add(ERROR, "maze-duplicate", f"{where}: identificatore gia' usato in {seen[model.id]}", file, at("id"))
            seen[model.id] = file
            for flag in model.flags:
                if lookup("room", flag) is None:
                    report.add(ERROR, "maze-flag-unknown", f"{where}: il flag '{flag}' non esiste", file, at("flags"))
            for place in model.mobs:
                if place.vnum not in mobs:
                    report.add(ERROR, "maze-mob-missing", f"{where}: il mob {place.vnum} non esiste", file, at("mobs"))
            for place in model.objects:
                if place.vnum not in objects:
                    report.add(ERROR, "maze-object-missing", f"{where}: l'oggetto {place.vnum} non esiste", file, at("objects"))
            if model.exit_vnum is not None and model.exit_vnum not in rooms:
                report.add(ERROR, "maze-exit-missing", f"{where}: la stanza d'uscita {model.exit_vnum} non esiste", file, at("exit_vnum"))
            if model.width * model.height > 1000:
                report.add(WARNING, "maze-big", f"{where}: {model.width * model.height} celle, molte per una sola istanza", file, at("width"))
