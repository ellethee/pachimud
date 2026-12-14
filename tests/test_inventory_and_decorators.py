"""Persistenza dell'inventario di Character e decoratori dei comandi."""

import asyncio
from typing import Any, cast
from types import SimpleNamespace as NS

import pytest

from pachimud.character.character import Character
from pachimud.command.registry import cooldown, not_while_fighting, requires_level
from pachimud.object.enums import ObjectWearPosition


# Salva/ricarica di inventario, equipaggiamento e cassetta su DB vero: tests/integration/test_persistence.py


def test_equipment_by_position(make_object) -> None:
    c = Character(name="x", level=10, strength=15, dexterity=10)
    helm, sword = make_object(vnum=6, weight=2), make_object(vnum=7, weight=3)
    assert c.wear(helm, ObjectWearPosition.HEAD) and not c.wear(sword, "head")  # posizione occupata
    assert c.equipped == {ObjectWearPosition.HEAD: helm} and c.carried_weight == 2
    assert c.remove("head") and not c.remove(ObjectWearPosition.HEAD) and c.equipped == {}


def test_take_respects_limits(make_object) -> None:
    c = Character(level=1, strength=0, dexterity=0)  # solo il livello: 25 di peso
    assert not c.take(make_object(weight=26)) and c.take(make_object(weight=25)) and len(c.inventory) == 1


def _player(level: int = 1, fighting: bool = False) -> NS:
    said: list[str] = []
    return NS(level=level, levels={}, is_fighting=fighting, cooldowns={}, t=lambda key: key, message=said.append, said=said)


def test_decorators() -> None:
    calls: list[int] = []

    @requires_level(5)
    @not_while_fighting
    @cooldown(60)
    async def cmd(player, *args):
        calls.append(len(args))

    low, busy, ok = _player(1), _player(9, True), _player(9)
    for p in (low, busy, ok, ok):
        asyncio.run(cast(Any, cmd(p, "a", "b")))
    assert calls == [2]  # solo la prima chiamata di chi puo'
    assert low.said == ["errors.level_required"]
    assert busy.said == ["errors.not_while_fighting"]
    assert ok.said == ["errors.cooldown"]


async def test_decorators_keep_sync_commands_sync() -> None:
    """Un comando sync resta sync dopo i decorator; uno async resta awaitable."""
    import inspect
    from types import SimpleNamespace

    from pachimud.command.registry import not_while_fighting

    player = SimpleNamespace(is_fighting=False)

    @not_while_fighting
    def sync_cmd(p, *args):
        return "sync"

    @not_while_fighting
    async def async_cmd(p, *args):
        return "async"

    assert sync_cmd(player) == "sync"
    assert not inspect.iscoroutinefunction(sync_cmd)
    assert await async_cmd(player) == "async"


def test_async_command_requires_coroutine() -> None:
    from pachimud.command.registry import COMMANDS, async_command

    with pytest.raises(TypeError):

        @async_command("zz_sync")
        def not_async(player, *args): ...

    @async_command("zz_async", aliases=("zza",))
    async def is_async(player, *args): ...

    assert COMMANDS["zz_async"] is COMMANDS["zza"] is is_async
    del COMMANDS["zz_async"], COMMANDS["zza"]


def test_parse_keeps_case_of_arguments() -> None:
    """Solo il nome del comando e' case-insensitive: il testo di say/tell resta com'e'."""
    from pachimud.command import discover_commands
    from pachimud.command.parser import parse

    discover_commands()
    func, args = parse("SAY Ciao Luca, come stai?")
    assert func is not None and func.name == "say"
    assert args == ["Ciao", "Luca,", "come", "stai?"]


def test_commands_accept_missing_arguments() -> None:
    """Ogni comando si puo' chiamare senza argomenti: un parametro obbligatorio farebbe un TypeError."""
    import inspect

    from pachimud.command import discover_commands
    from pachimud.command.registry import COMMANDS

    discover_commands()
    for cmd in COMMANDS.values():
        params = list(inspect.signature(cmd, follow_wrapped=False).parameters.values())[1:]  # senza `character`
        required = [p.name for p in params if p.default is p.empty and p.kind is p.POSITIONAL_OR_KEYWORD]
        assert not required, (cmd.name, required)
