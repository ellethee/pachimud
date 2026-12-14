"""`open`/`close`/`lock`/`unlock` su porte e contenitori."""

from types import SimpleNamespace as NS

from pachimud.command import actions_doors_containers as actions
from pachimud.object.enums import ObjectWearPosition
from pachimud.object.object import Object
from typing import Any, cast

import pytest

from pachimud.object.schema.loader_object import ContainerProto
from pachimud.zone.room.enums import Direction, DoorFlag
from pachimud.zone.room.room import Exit

P = "commands.actions"
# la logica riceve gia' il bersaglio; i comandi registrati lo cercano dalle parole digitate
open_cmd, close_cmd, lock_cmd, unlock_cmd = actions.do_open, actions.do_close, actions.do_lock, actions.do_unlock


def _world(keywords: str | None = "porta", locked: bool = False, is_open: bool = False):
    """Due stanze con una porta tra loro (nord da 1, sud da 2) e un personaggio che registra i messaggi."""
    echoes: list[tuple] = []
    rooms: dict = {}
    for vnum in (1, 2):
        rooms[vnum] = NS(vnum=vnum, name=f"Stanza {vnum}", description="", objects_present=[], exits={}, rooms=rooms, echo=lambda key, **kw: echoes.append((key, kw)))
    kw = dict(door_flag=DoorFlag.CLOSABLE, is_open=is_open, is_locked=locked, key_vnum=77, keywords=keywords)
    north = Exit(direction=Direction.NORTH, target_vnum=2, room=rooms[1], **kw)  # type: ignore[arg-type]
    south = Exit(direction=Direction.SOUTH, target_vnum=1, room=rooms[2], **kw)  # type: ignore[arg-type]
    rooms[1].exits[Direction.NORTH], rooms[2].exits[Direction.SOUTH] = north, south
    said: list[str] = []
    ch = NS(
        name="Bo", gender="other", inventory=[], equipped={}, message=said.append, t=lambda key, **kw: key,
        qrm=lambda **kw: said.append(f"{kw['to_me']}|{kw['to_room']}"),
    )
    return ch, north, south, said, echoes


def _container(flags: Any, key: int | None = 5) -> Object:
    proto = ContainerProto(
        vnum=9, keywords="baule", short_description="un baule", long_description="x", object_type="CONTAINER",
        container_flags=flags, key_vnum=key,
    )  # type: ignore[arg-type]
    return Object(proto=proto)


def _key(vnum: int) -> Object:
    return NS(vnum=vnum)  # type: ignore[return-value]


def test_open_and_close_door_change_both_sides_and_tell_the_other_room() -> None:
    ch, north, south, said, echoes = _world()
    open_cmd(ch, north)  # type: ignore[arg-type]
    assert north.is_open and south.is_open
    assert said == [f"{P}.open.player.done|{P}.open.room.door_female"]
    assert echoes == [(f"{P}.open.other.female", dict(door="porta", direction="south"))]
    echoes.clear()
    close_cmd(ch, north)  # type: ignore[arg-type]
    assert not north.is_open and not south.is_open
    assert echoes[0][0] == f"{P}.close.other.female"
    close_cmd(ch, north)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.close.errors.already_closed_female"


def test_door_gender_and_no_keyword_and_secret_variants() -> None:
    ch, north, _, said, echoes = _world(keywords="portone")
    north.is_male = True
    open_cmd(ch, north)  # type: ignore[arg-type]
    open_cmd(ch, north)  # type: ignore[arg-type]
    assert said[0].endswith("door_male") and said[-1] == f"{P}.open.errors.already_open_male"
    ch, north, south, said, echoes = _world(keywords=None)
    open_cmd(ch, north)  # type: ignore[arg-type]
    assert said[0].endswith("door_plain") and echoes[0][0] == f"{P}.open.other.plain"
    ch, north, south, said, echoes = _world(keywords="secret")
    open_cmd(ch, north)  # type: ignore[arg-type]
    assert said[0].endswith("door_secret")
    echoes.clear()
    close_cmd(ch, north)  # type: ignore[arg-type]
    assert echoes == []  # chiudere un passaggio segreto non avvisa dall'altra parte


def test_locked_door_needs_the_key_in_inventory_or_in_hand() -> None:
    ch, north, south, said, _ = _world(locked=True)
    open_cmd(ch, north)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.open.errors.locked_door_female" and not north.is_open
    unlock_cmd(ch, north)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.unlock.errors.no_key"
    ch.inventory.append(_key(78))
    unlock_cmd(ch, north)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.unlock.errors.no_key"  # chiave sbagliata
    ch.equipped[ObjectWearPosition.HEAD] = _key(77)  # indossata altrove: la ricerca della chiave guarda solo inventario e mano (HOLD)
    unlock_cmd(ch, north)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.unlock.errors.no_key"
    ch.equipped.clear()
    ch.equipped[ObjectWearPosition.HOLD] = _key(77)  # impugnata
    unlock_cmd(ch, north)  # type: ignore[arg-type]
    assert not north.is_locked and not south.is_locked
    unlock_cmd(ch, north)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.unlock.errors.not_locked"


def test_lock_door_requires_closed_and_locks_both_sides() -> None:
    ch, north, south, said, _ = _world(is_open=True)
    ch.inventory.append(_key(77))
    lock_cmd(ch, north)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.lock.errors.close_first"
    close_cmd(ch, north)  # type: ignore[arg-type]
    lock_cmd(ch, north)  # type: ignore[arg-type]
    assert north.is_locked and south.is_locked
    lock_cmd(ch, north)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.lock.errors.already_locked"


def test_exit_without_a_door_cannot_be_opened() -> None:
    ch, north, *_ = _world()
    north.door_flag = DoorFlag.NONE
    for cmd in (open_cmd, close_cmd, lock_cmd, unlock_cmd):
        cmd(ch, north)  # type: ignore[arg-type]
    assert [m.split(".")[-1] for m in ch.message.__self__[-4:]] == ["not_door"] * 4  # type: ignore[attr-defined]


def test_container_open_close_and_flags_from_prototype() -> None:
    ch, *_ = _world()
    said = ch.message.__self__  # type: ignore[attr-defined]
    box = _container(["CLOSEABLE", "CLOSED"])
    open_cmd(ch, box)  # type: ignore[arg-type]
    assert not box.is_closed and said[-1] == f"{P}.open.player.done|{P}.open.room.object"
    open_cmd(ch, box)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.open.errors.already_open"
    close_cmd(ch, box)  # type: ignore[arg-type]
    assert box.is_closed
    fixed = _container(["CLOSED"])  # chiuso ma senza coperchio apribile
    open_cmd(ch, fixed)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.open.errors.not_closable" and fixed.is_closed


def test_locked_container_and_not_a_container() -> None:
    ch, *_ = _world()
    said = ch.message.__self__  # type: ignore[attr-defined]
    box = _container(["CLOSEABLE", "CLOSED", "LOCKED"])
    open_cmd(ch, box)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.open.errors.locked"
    unlock_cmd(ch, box)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.unlock.errors.no_key"
    ch.inventory.append(_key(5))
    unlock_cmd(ch, box)  # type: ignore[arg-type]
    open_cmd(ch, box)  # type: ignore[arg-type]
    assert not box.is_closed and not box.is_locked
    close_cmd(ch, box)  # type: ignore[arg-type]
    lock_cmd(ch, box)  # type: ignore[arg-type]
    assert box.is_locked
    nokey = _container(["CLOSEABLE", "CLOSED"], key=None)
    lock_cmd(ch, nokey)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.lock.errors.no_lock"
    from pachimud.object.schema.loader_object import GenericProto

    rock = Object(GenericProto(vnum=1, keywords="x", short_description="x", long_description="x", object_type="TRASH"))
    open_cmd(ch, rock)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.open.errors.not_container"


def test_direction_opposite() -> None:
    assert [d.opposite for d in Direction] == [Direction.SOUTH, Direction.WEST, Direction.NORTH, Direction.EAST, Direction.DOWN, Direction.UP]


def test_find_door_with_keyword_and_direction() -> None:
    ch, north, south, said, _ = _world(keywords="portone")
    ch.room = north.room
    ch.room.exits[Direction.EAST] = Exit(direction=Direction.EAST, target_vnum=2, room=north.room, keywords="cancello", door_flag=DoorFlag.CLOSABLE)  # type: ignore[arg-type]
    find = actions.find_door_target
    prefix = "commands.actions.open"
    assert find(ch, prefix, "portone", "north") is north  # type: ignore[arg-type]
    assert find(ch, prefix, "port", "n") is north  # type: ignore[arg-type]  # prefissi
    assert find(ch, prefix, "cancello", "east") is ch.room.exits[Direction.EAST]  # type: ignore[arg-type]
    assert find(ch, prefix, "portone", "east") is None and said[-1] == "commands.actions.door.errors.not_there"  # type: ignore[arg-type]
    assert find(ch, prefix, "portone", "xx") is None and said[-1] == "commands.actions.door.errors.not_direction"  # type: ignore[arg-type]
    assert find(ch, prefix, "portone", "south") is None  # type: ignore[arg-type]  # nessuna uscita a sud
    assert find(ch, prefix, None, None) is None and said[-1] == f"{prefix}.help.usage"  # type: ignore[arg-type]


def test_find_door_without_direction_uses_keyword_or_object() -> None:
    ch, north, *_ = _world(keywords="portone")
    ch.room = north.room
    assert actions.find_door_target(ch, "commands.actions.open", "portone", None) is north  # type: ignore[arg-type]
    box = _container(["CLOSEABLE"])
    ch.inventory.append(box)
    assert actions.find_door_target(ch, "commands.actions.open", "baule", None) is box  # type: ignore[arg-type]
    assert actions.find_door_target(ch, "commands.actions.open", "drago", None) is None  # type: ignore[arg-type]


def test_no_keyword_door_answers_to_any_word_in_that_direction_but_secret_needs_secret() -> None:
    ch, north, *_ = _world(keywords=None)
    ch.room = north.room
    assert actions.find_door_target(ch, "p", "porta", "north") is north  # type: ignore[arg-type]
    ch, north, *_ = _world(keywords="secret")
    ch.room = north.room
    assert actions.find_door_target(ch, "p", "porta", "north") is None  # type: ignore[arg-type]
    assert actions.find_door_target(ch, "p", "secret", "north") is north  # type: ignore[arg-type]


def test_pick_unlocks_without_a_key_on_both_sides_and_object() -> None:
    ch, north, south, said, _ = _world(locked=True)
    actions.do_pick(ch, north)  # type: ignore[arg-type]
    assert not north.is_locked and not south.is_locked
    assert said[-1] == f"{P}.pick.player.done|{P}.pick.room.door_female"
    actions.do_pick(ch, north)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.pick.errors.not_locked"
    ch, north, *_ = _world(is_open=True)
    ch.message = (said2 := []).append  # type: ignore[assignment]
    actions.do_pick(ch, north)  # type: ignore[arg-type]
    assert said2 == [f"{P}.pick.errors.not_closed"]
    box = _container(["CLOSEABLE", "CLOSED", "LOCKED"])
    ch.qrm = lambda **kw: said2.append(kw["to_me"])  # type: ignore[assignment]
    actions.do_pick(ch, box)  # type: ignore[arg-type]
    assert not box.is_locked and said2[-1] == f"{P}.pick.player.done"


def test_pick_refuses_pickproof_and_lockless_doors_and_containers() -> None:
    ch, north, south, said, _ = _world(locked=True)
    north.door_flag = DoorFlag.PICKPROOF
    actions.do_pick(ch, north)  # type: ignore[arg-type]
    assert north.is_locked and said[-1] == f"{P}.pick.errors.pickproof"
    north.door_flag, north.key_vnum = DoorFlag.CLOSABLE, None
    actions.do_pick(ch, north)  # type: ignore[arg-type]
    assert said[-1] == f"{P}.pick.errors.no_lock"
    box = _container(["CLOSEABLE", "CLOSED", "LOCKED", "PICKPROOF"])
    actions.do_pick(ch, box)  # type: ignore[arg-type]
    assert box.is_locked and said[-1] == f"{P}.pick.errors.pickproof"
    actions.do_pick(ch, _container(["CLOSEABLE", "CLOSED"], key=None))  # type: ignore[arg-type]
    assert said[-1] == f"{P}.pick.errors.no_lock"


def test_pick_needs_a_thief_or_monk_and_the_skill_roll(fake_world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """`pick`: prima la classe (ladro o monaco, "Non sei un ladro!") e il tiro sull'abilita' `pick_lock` (fallire avvisa,
    insegna e fa aspettare 4 round); solo dopo si cerca la serratura."""
    from pachimud.character.character import Character

    world, room, _ = fake_world
    room.exits = {}
    said: list[str] = []

    def pg(**kw: Any) -> Character:
        c = Character(srv=world, name="Bo", **kw,  # type: ignore[arg-type]
                      player=cast(Any, type("Pl", (), {"language": "en", "t": lambda s, k, **a: k, "send_message": said.append})()))
        c.room = room
        c.qrm = lambda **kw: said.append(kw["to_me"])  # type: ignore[method-assign]
        return c

    box = _container(["CLOSEABLE", "CLOSED", "LOCKED"])
    room.objects_present.append(box)
    actions.pick_cmd(pg(class_levels={"warrior": 10}, skill_percentages={"pick_lock": 100}), "baule")
    assert box.is_locked and said[-1] == f"{P}.pick.errors.not_thief"
    thief = pg(class_levels={"thief": 10}, skill_percentages={"pick_lock": 40})
    monkeypatch.setattr("pachimud.command.actions_doors_containers.randint", lambda a, b: 41)
    monkeypatch.setattr("pachimud.fight.combat.randint", lambda a, b: 101)  # sbagliando si impara sempre
    actions.pick_cmd(thief, "baule")
    assert box.is_locked and said[-2:] == [f"{P}.pick.errors.failed", "fight.learned_from_mistake"] and thief.wait_until > 0
    assert thief.skill_percentages["pick_lock"] == 41
    monkeypatch.setattr("pachimud.command.actions_doors_containers.randint", lambda a, b: 40)
    actions.pick_cmd(pg(class_levels={"monk": 20}, skill_percentages={"pick_lock": 40}), "baule")
    assert not box.is_locked and said[-1] == f"{P}.pick.player.done"
