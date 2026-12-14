"""Editor delle stanze da gioco (`redit`): modifica i `rooms*.yaml` della zona, che restano la fonte di verita' del mondo.

Ogni modifica si fa sul file che definisce la stanza (con ruamel in round-trip: commenti e stile restano) ed e' controllata con lo schema
`RoomProto` prima di scrivere; il file vecchio resta come `<file>.bak`. Dopo la scrittura il chiamante ricarica la zona (`reload_zone`)."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from io import StringIO
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

from pachimud.zone.room.schema.loader_room import LoaderRoomsFile

if TYPE_CHECKING:
    from pachimud.zone.zone import Zone

NEW_FILE = "rooms.yaml"
"""Il file della zona dove nascono le stanze nuove (e che si crea se manca)."""


class EditError(Exception):
    """Un'modifica non applicabile: il messaggio e' la chiave di `commands.redit.errors` (con i suoi parametri in `params`)."""

    def __init__(self, key: str, **params: Any) -> None:
        super().__init__(key)
        self.key, self.params = key, params


def yaml_rt() -> YAML:
    """Il lettore/scrittore ruamel con lo stile dei file di zona (liste con trattino rientrato, righe lunghe intere)."""
    y = YAML()
    y.preserve_quotes = True
    y.width = 4096
    y.indent(mapping=2, sequence=4, offset=2)
    return y


def room_file(zone: Zone, vnum: int) -> Path | None:
    """Il file `room*.yaml` che definisce la stanza `vnum` (l'ultimo strato che la nomina), o `None`."""
    found = None
    for path in zone.paths:
        for file in sorted(path.rglob("room*.yaml")):
            data = yaml_rt().load(file) or {}
            if any(r.get("vnum") == vnum for r in data.get("rooms") or []):
                found = file
    return found


def save(file: Path, data: Any, model: Any = LoaderRoomsFile) -> None:
    """Controlla `data` con lo schema `model` (di default quello delle stanze) e, se va bene, scrive `file` lasciando il vecchio in `file.bak`."""
    out = StringIO()
    yaml_rt().dump(data, out)
    try:
        model.model_validate(yaml_rt().load(out.getvalue()))
    except ValidationError as exc:
        raise EditError("invalid", error=str(exc.errors()[0]["msg"])) from exc
    if file.exists():
        shutil.copyfile(file, file.with_name(file.name + ".bak"))
    file.write_text(out.getvalue(), encoding="utf-8")


def edit_room(zone: Zone, vnum: int, change: Callable[[CommentedMap], None]) -> None:
    """Applica `change` alla stanza `vnum` (la mappa YAML) e salva il file che la definisce."""
    file = room_file(zone, vnum)
    if file is None:
        raise EditError("no_file", vnum=vnum)
    data = yaml_rt().load(file)
    room = next(r for r in data["rooms"] if r.get("vnum") == vnum)
    change(room)
    save(file, data)


def create_room(zone: Zone, vnum: int, name: str, exits: dict[str, int] | None = None) -> None:
    """Aggiunge a `rooms.yaml` della zona una stanza vuota `vnum` (dentro l'intervallo della zona), con le uscite date."""
    if not zone.bottom_vnum <= vnum <= zone.top_vnum:
        raise EditError("out_of_zone", vnum=vnum, low=zone.bottom_vnum, high=zone.top_vnum)
    if room_file(zone, vnum) is not None or vnum in zone.rooms:
        raise EditError("exists", vnum=vnum)
    file = Path(zone.path) / NEW_FILE
    data = yaml_rt().load(file) if file.exists() else CommentedMap({"rooms": CommentedSeq()})
    if data.get("rooms") is None:
        data["rooms"] = CommentedSeq()
    room = CommentedMap({"vnum": vnum, "name": name, "description": name, "sector_type": "INSIDE"})
    if exits:
        room["exits"] = CommentedMap({d: CommentedMap({"target_vnum": t}) for d, t in exits.items()})
    data["rooms"].append(room)
    save(file, data)


def free_vnum(zone: Zone) -> int:
    """Il primo vnum libero dell'intervallo della zona."""
    used = set(zone.rooms)
    for path in zone.paths:
        for file in path.rglob("room*.yaml"):
            used |= {r.get("vnum") for r in (yaml_rt().load(file) or {}).get("rooms") or []}
    for vnum in range(zone.bottom_vnum, zone.top_vnum + 1):
        if vnum not in used:
            return vnum
    raise EditError("zone_full", low=zone.bottom_vnum, high=zone.top_vnum)
