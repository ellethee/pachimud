"""`find_path` (percorso fra stanze) e `track`."""

from types import SimpleNamespace as NS
from typing import Any, cast

from pachimud.zone.pathfinding import find_path
from pachimud.zone.room.enums import Direction, DoorFlag


def _room(vnum: int, zone: int = 1, flags: list[str] | None = None) -> Any:
    return NS(vnum=vnum, zone_id=zone, flags=flags or [], exits={})


def _link(a: Any, direction: Direction, b: Any, door: DoorFlag = DoorFlag.NONE, is_open: bool = True, locked: bool = False) -> None:
    a.exits[direction] = NS(target_room=b, door_flag=door, is_open=is_open, is_locked=locked)


def test_find_path_prende_la_prima_uscita_del_percorso_piu_corto() -> None:
    a, b, c, d = (_room(i) for i in (1, 2, 3, 4))
    _link(a, Direction.NORTH, b)
    _link(b, Direction.EAST, c)
    _link(a, Direction.WEST, d)  # vicolo cieco
    assert find_path(a, lambda r: r is c, 10) == Direction.NORTH
    assert find_path(a, lambda r: r is a, 10) is None  # gia' qui
    assert find_path(a, lambda r: r is c, 0) is None  # profondita' 0: non si visita nulla (`count < depth`)


def test_find_path_porte_zone_death_e_no_track() -> None:
    a, b, c = _room(1), _room(2, zone=2), _room(3)
    _link(a, Direction.NORTH, b, DoorFlag.CLOSABLE, is_open=False)
    _link(b, Direction.NORTH, c)
    assert find_path(a, lambda r: r is c, 10) is None  # porta chiusa
    assert find_path(a, lambda r: r is c, 10, thru_doors=True) == Direction.NORTH  # chiusa ma non a chiave
    a.exits[Direction.NORTH].is_locked = True
    assert find_path(a, lambda r: r is c, 10, thru_doors=True) is None
    a.exits[Direction.NORTH].is_locked = False
    assert find_path(a, lambda r: r is c, 10, in_zone=True, thru_doors=True) is None  # b e' di un'altra zona
    b.flags = ["DEATH"]
    assert find_path(a, lambda r: r is c, 10, thru_doors=True) is None
    a.flags = ["NO_TRACK"]
    b.flags = []
    assert find_path(a, lambda r: r is c, 10, thru_doors=True) is None
    assert cast(Any, Direction.NORTH) == 0
