"""Controlli di `pachimud validate` sui trasporti pubblici (`docs/trasporti.md`).

Codici (errori): `transport-duplicate` (id gia' usato), `transport-room-missing` (mezzo o fermata inesistenti),
`transport-vehicle-flag` (la stanza del mezzo non ha il flag `TRANSPORT`), `transport-vehicle-shared` (due linee con lo stesso mezzo)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any
from pachimud.content.flags import lookup

if TYPE_CHECKING:
    from .validate import Report


def check_transports(report: "Report", files: list[tuple[Any, Path]], rooms: dict[int, Any]) -> None:
    """Valida i `transport*.yaml` gia' letti contro le stanze delle zone."""

    from .validate import ERROR, yaml_line  # in funzione: rompe un ciclo di import

    seen: dict[str, Path] = {}
    vehicles: dict[int, str] = {}
    for data, file in files:
        for i, line in enumerate(data.transports):
            where = f"linea {line.id}"
            if line.id in seen:
                report.add(ERROR, "transport-duplicate", f"{where}: id gia' definito in {seen[line.id]}", file, yaml_line(file, ("transports", i, "id")))
            seen[line.id] = file
            if line.vehicle_room not in rooms:
                report.add(ERROR, "transport-room-missing", f"{where}: la stanza del mezzo {line.vehicle_room} non esiste", file, yaml_line(file, ("transports", i, "vehicle_room")))
            elif "TRANSPORT" not in {getattr(lookup("room", f), "name", "") for f in rooms[line.vehicle_room][3].flags}:
                report.add(ERROR, "transport-vehicle-flag", f"{where}: la stanza {line.vehicle_room} e' il mezzo ma non ha il flag TRANSPORT", file, yaml_line(file, ("transports", i, "vehicle_room")))
            if line.vehicle_room in vehicles:
                report.add(ERROR, "transport-vehicle-shared", f"{where}: il mezzo {line.vehicle_room} e' gia' della linea {vehicles[line.vehicle_room]}", file, yaml_line(file, ("transports", i, "vehicle_room")))
            vehicles[line.vehicle_room] = line.id
            for j, stop in enumerate(line.stops):
                if stop not in rooms:
                    report.add(ERROR, "transport-room-missing", f"{where}: la fermata {stop} non esiste", file, yaml_line(file, ("transports", i, "stops", j)))
