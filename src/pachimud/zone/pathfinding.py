"""Ricerca del percorso fra stanze: visita in ampiezza dalla stanza di partenza fino a una stanza
che soddisfa un predicato, e dice quale uscita prendere per arrivarci."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from typing import TYPE_CHECKING

from pachimud.zone.room.enums import DoorFlag

if TYPE_CHECKING:
    from pachimud.zone.room.enums import Direction
    from pachimud.zone.room.room import Room


def find_path(start: Room, predicate: Callable[[Room], bool], depth: int, in_zone: bool = False, thru_doors: bool = False) -> Direction | None:
    """L'uscita di `start` da cui parte il percorso piu' corto verso la prima stanza (oltre quella di partenza) per cui `predicate`
    e' vera; `None` se non c'e' (o se `start` stessa soddisfa il predicato, o e' `NO_TRACK`). `depth`: al massimo cosi' tante
    stanze visitate; `in_zone`: solo stanze della stessa zona; `thru_doors`: attraversa le porte chiuse
    ma non quelle chiuse a chiave; altrimenti le porte chiuse bloccano. Le stanze `DEATH` non si visitano."""
    if predicate(start) or "NO_TRACK" in {f.upper() for f in start.flags}:
        return None
    first: dict[int, Direction] = {}
    seen = {start.vnum}
    queue: deque[Room] = deque([start])
    count = 0
    while queue:
        here = queue.popleft()
        if in_zone and here.zone_id != start.zone_id:
            continue
        for direction, door in here.exits.items():
            nxt = door.target_room
            if nxt is None or (door.is_locked if thru_doors else door.door_flag != DoorFlag.NONE and not door.is_open):
                continue
            way = first.get(here.vnum, direction)
            if predicate(nxt):
                return way
            if nxt.vnum not in seen and count < depth and "DEATH" not in {f.upper() for f in nxt.flags}:
                count += 1
                seen.add(nxt.vnum)
                first[nxt.vnum] = way
                queue.append(nxt)
    return None
