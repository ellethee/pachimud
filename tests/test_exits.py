"""Porte che si aprono con `pull`, `dig`... (`open_cmd`) e uscite da scalare (`EX_CLIMB`)."""

from types import SimpleNamespace as NS

from pachimud.character.enums import Position
from pachimud.command import actions_doors_containers as doors
from pachimud.command import exits
from pachimud.object.enums import ObjectWearPosition
from pachimud.zone.room.enums import Direction, DoorFlag
from pachimud.zone.room.room import Exit

C = "commands.exits.common"


def _world(open_cmd: str | None = "pull", locked: bool = False, climb: bool = False, skill: int = 100):
    """Due stanze con un'uscita fra loro e un personaggio che registra messaggi e movimenti."""
    rooms: dict = {}
    echoes: list[str] = []
    for vnum in (1, 2):
        rooms[vnum] = NS(vnum=vnum, name=f"S{vnum}", objects_present=[], exits={}, rooms=rooms, echo=lambda key, **kw: echoes.append(key))
    kw = dict(door_flag=DoorFlag.CLOSABLE if not climb else DoorFlag.NONE, is_open=False, is_locked=locked, keywords="leva", open_cmd=open_cmd, climb=climb)
    north = Exit(direction=Direction.NORTH, target_vnum=2, room=rooms[1], **kw)  # type: ignore[arg-type]
    south = Exit(direction=Direction.SOUTH, target_vnum=1, room=rooms[2], **kw)  # type: ignore[arg-type]
    rooms[1].exits[Direction.NORTH], rooms[2].exits[Direction.SOUTH] = north, south
    said: list[str] = []
    moves: list[int] = []
    ch = NS(
        name="Bo", gender="other", inventory=[], equipped={}, message=said.append, t=lambda key, **kw: key, room=rooms[1],
        move_max=100, move_current=100, mounted_on=None, skill_percentages={"climb": skill}, is_mob=False, levels={"thief": 1},
        hit_points_current=50, position=Position.STANDING, wait_until=0, srv=None,
        is_affected=lambda flag: False, move_to_room=lambda vnum, direction=None: moves.append(vnum),
        qrm=lambda **kw: said.append(f"{kw['to_me']}|{kw['to_room']}"),
    )
    return ch, north, south, said, echoes, moves


def test_pull_opens_and_closes_a_door_on_both_sides() -> None:
    ch, north, south, said, echoes, _ = _world()
    exits.open_exit(ch, "pull", "leva", "north")  # type: ignore[arg-type]
    assert north.is_open and south.is_open and said[-1] == f"{C}.player.open"
    exits.open_exit(ch, "pull", "leva", "north")  # type: ignore[arg-type]
    assert not north.is_open and not south.is_open and said[-1] == f"{C}.player.close"


def test_a_door_answers_only_to_its_own_command_and_not_to_open() -> None:
    ch, north, _, said, _, _ = _world()
    exits.open_exit(ch, "push", "leva", "north")  # type: ignore[arg-type]
    assert not north.is_open and said[-1] == f"{C}.errors.elsewhere"
    doors.do_open(ch, north)  # type: ignore[arg-type]
    assert not north.is_open and said[-1].endswith("open.errors.other_cmd_female")


def test_a_locked_door_resists_pull_but_not_dig() -> None:
    ch, north, _, said, _, _ = _world(locked=True)
    exits.open_exit(ch, "pull", "leva", "north")  # type: ignore[arg-type]
    assert not north.is_open and said[-1] == f"{C}.errors.locked_female"
    ch, north, _, said, _, _ = _world(open_cmd="dig", locked=True)
    exits.open_exit(ch, "dig", "leva", "north")  # type: ignore[arg-type]
    assert not north.is_open and said[-1] == f"{C}.errors.tool"  # senza attrezzo
    ch.equipped[ObjectWearPosition.WIELD] = NS(proto=NS(extra_flags=["DIG"]))
    exits.open_exit(ch, "dig", "leva", "north")  # type: ignore[arg-type]
    assert north.is_open and north.back.is_open  # type: ignore[union-attr]
    exits.open_exit(ch, "dig", "leva", "north")  # type: ignore[arg-type]
    assert said[-1] == f"{C}.errors.nothing_more_dig"


def test_climb_needs_a_climb_exit_the_skill_and_a_roll() -> None:
    ch, _, _, said, _, moves = _world(open_cmd=None, climb=True)
    exits.climb_cmd(ch, "south")  # type: ignore[arg-type]
    assert said[-1] == "skill:climb.errors.way" and not moves
    exits.climb_cmd(ch, "north")  # type: ignore[arg-type]
    assert moves == [2] and ch.move_current == 80  # 10 per provare, 10 se riesce
    ch, _, _, said, _, moves = _world(open_cmd=None, climb=True, skill=0)
    exits.climb_cmd(ch, "north")  # type: ignore[arg-type]
    assert not moves and ch.position == Position.SITTING and ch.hit_points_current < 50
    assert "skill:climb.errors.nuances" in said
