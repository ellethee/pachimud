"""Estensione `pachimud.extras.challenge` (manuale 8.3): tre passi, tempi, esito, niente hole, PKILL ammesso a sfida iniziata, DB di prova; e, spenta, niente."""

import importlib

import sqlite3
from pathlib import Path
from fakes import NS
from collections.abc import Iterator
from typing import Any, cast

import pytest

from pachimud import hooks, registries
from pachimud.character.character import Character
from pachimud.command.registry import COMMANDS
from pachimud.database import migrate
from pachimud.extras.challenge.balance import balance
from pachimud.extras import challenge as extension_module
from pachimud.extras.challenge import service as duel
from pachimud.weather import events


@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima."""
    snap = registries.snapshot()
    importlib.reload(importlib.import_module("pachimud.extras.challenge.commands"))
    extension_module.register()
    yield
    registries.restore(snap)


@pytest.fixture(autouse=True)
def _clock(monkeypatch: Any) -> Iterator[list[float]]:
    """Orologio finto (`clock[0]`) e nessuna sfida rimasta da altri test."""
    clock = [1000.0]
    monkeypatch.setattr(duel, "now", lambda: clock[0])
    duel.DUELS.clear()
    yield clock
    duel.DUELS.clear()


def _pg(world: Any, room: Any, name: str) -> tuple[Character, list[str]]:
    said: list[str] = []
    pl = type("Pl", (), {"language": "en", "t": lambda s, k, **a: k, "send_message": said.append, "tell": lambda s, *lines: said.extend(lines)})()
    c = Character(srv=world, name=name, hit_points_current=10, hit_points_max=10, experience=1000, player=cast(Any, pl))
    c.room = room
    world.pcs[name] = NS(character=c)
    item = NS(keywords="spada", short_description=f"spada di {name}", no_drop=False, can_see=True)
    c.inventory.append(cast(Any, item))
    return c, said


@pytest.fixture
def two(fake_world: Any, monkeypatch: Any) -> tuple[Character, Character, list[str], list[str]]:
    world, room, _ = fake_world
    world.pcs = {}
    monkeypatch.setattr("pachimud.shop.keeper.find_item", lambda items, word, ch: next((i for i in items if i.keywords.startswith(word)), None))
    a, sa = _pg(world, room, "Alfa")
    b, sb = _pg(world, room, "Beta")
    return a, b, sa, sb


def _declare(a: Character, b: Character, clock: list[float]) -> duel.Duel:
    COMMANDS["challenge"](a, "Beta", "spada")
    COMMANDS["challenge"](b, "Alfa", "spada")
    COMMANDS["challenge"](a, "Beta")
    d = duel.find(a)
    assert d is not None and d.stage == 3
    clock[0] += balance.preparation_seconds
    duel.update(a.srv)
    assert d.started
    return d


def test_three_steps_declare_and_timing(two: Any, _clock: list[float]) -> None:
    a, b, sa, sb = two
    COMMANDS["challenge"](a, "Beta", "spada")
    assert duel.find(a).stage == 1 and sb[-1] == "fight.duel.received"  # type: ignore[union-attr]
    COMMANDS["challenge"](b, "Alfa", "spada")
    assert duel.find(b).stage == 2  # type: ignore[union-attr]
    COMMANDS["challenge"](a, "Beta")
    d = duel.active(a)
    assert d is not None and d.stage == 3 and not d.started and sa[-1] == "fight.duel.declared"
    COMMANDS["challenge"](a, "tempo")
    assert sa[-1] == "commands.duel.preparation"
    _clock[0] += balance.preparation_seconds
    duel.update(a.srv)
    COMMANDS["challenge"](b, "info")
    assert d.started and sb[-1] == "commands.duel.running"
    _clock[0] += balance.duration_seconds
    duel.update(a.srv)
    assert duel.find(a) is None and sa[-1] == "fight.duel.draw"  # scaduto senza morti: nessun vincitore


def test_a_step_missed_within_a_minute_cancels_the_duel(two: Any, _clock: list[float]) -> None:
    a, b, sa, _ = two
    COMMANDS["challenge"](a, "Beta", "spada")
    _clock[0] += balance.step_seconds + 1
    COMMANDS["challenge"](b, "Alfa", "spada")  # tardi: la sfida non c'e' piu', e' una nuova offerta di Beta
    assert duel.find(a).challenger is b and "fight.duel.expired" in sa  # type: ignore[union-attr]


def test_cannot_challenge_yourself_or_without_a_stake(two: Any) -> None:
    a, b, sa, _ = two
    COMMANDS["challenge"](a, "Alfa", "spada")
    assert sa[-1] == "fight.duel.self"
    COMMANDS["challenge"](a, "Beta", "niente")
    assert sa[-1] == "fight.duel.no_item" and duel.find(a) is None


def test_winner_takes_the_stake_loser_pays_five_percent_and_no_hole(two: Any, _clock: list[float]) -> None:
    a, b, _, _ = two
    d = _declare(a, b, _clock)
    stake_b = d.stake_b
    assert duel.settle(b, a) is True  # b e' ucciso da a: niente hole
    assert stake_b in a.inventory and stake_b not in b.inventory and b.experience == 950
    assert duel.stats(a) == {"wins": 1, "losses": 0, "points": balance.points_per_win} and duel.stats(b)["losses"] == 1
    assert duel.find(a) is None


def test_a_follower_kill_counts_and_a_stray_mob_does_not(two: Any, _clock: list[float]) -> None:
    a, b, _, _ = two
    _declare(a, b, _clock)
    stray = NS(is_mob=True, following=None, is_affected=lambda x: False)
    assert duel.settle(b, stray) is False and b.experience == 1000  # il normale hole resta
    pet = NS(is_mob=True, following=a, is_affected=lambda x: x == "CHARM")
    assert duel.settle(b, pet) is True and duel.stats(a)["wins"] == 1


def test_arena_death_costs_nothing(fake_world: Any, two: Any) -> None:
    a, b, _, _ = two
    a.room.flags = ["ARENA"]
    assert hooks.death_no_hole(a, b) is True and a.experience == 1000
    a.room.flags = []
    assert hooks.death_no_hole(a, b) is False


def test_pkill_is_forbidden_except_in_the_arena_or_a_started_duel(two: Any, _clock: list[float]) -> None:
    a, b, _, _ = two
    assert hooks.pvp_error(a, b) == "fight.pvp.no_pkill"
    a.room.flags = ["ARENA"]
    assert hooks.pvp_error(a, b) is None
    a.room.flags = []
    COMMANDS["challenge"](a, "Beta", "spada")
    COMMANDS["challenge"](b, "Alfa", "spada")
    COMMANDS["challenge"](a, "Beta")
    assert hooks.pvp_error(a, b) is not None  # in preparazione non si combatte
    _clock[0] += balance.preparation_seconds
    duel.update(a.srv)
    assert hooks.pvp_error(a, b) is None and hooks.pvp_error(a, NS()) is None  # un mob: nessun divieto


def test_ranking_needs_200_points_and_a_duel(two: Any) -> None:
    a, b, sa, _ = two
    duel.stats(a).update(points=250, wins=2)
    duel.stats(b).update(points=300)  # punti ma nessuna sfida: fuori
    assert duel.ranking(a.srv) == [a]
    COMMANDS["challenge"](a, "classifica")
    assert "commands.duel.ranking_line" in sa[-1]
    COMMANDS["challenge"](a, "statistiche")
    assert sa[-1] == "commands.duel.stats"


def test_challenge_table_is_created_by_init(tmp_path: Path) -> None:
    url = f"sqlite+aiosqlite:///{tmp_path / 'd.db'}"
    migrate.init(url)
    con = sqlite3.connect(tmp_path / "d.db")
    assert "data" in {r[1] for r in con.execute("pragma table_info(ext_challenge)")}
    con.close()


def test_d4_can_fight_allows_arena_and_started_duel(two: Any, _clock: list[float]) -> None:
    """`can_fight` ammette i giocatori quando `pvp_error` e' None (arena o sfida iniziata) anche con `pvp: false`."""
    from pachimud.fight.combat import can_fight

    a, b, _, _ = two
    a.srv.cfg = NS(pvp=False)
    assert not can_fight(a, b)
    a.room.flags = ["ARENA"]
    assert can_fight(a, b)
    a.room.flags = []
    _declare(a, b, _clock)
    assert can_fight(a, b)


def test_quit_is_blocked_during_a_declared_duel_and_off_there_is_nothing(two: Any, _clock: list[float]) -> None:
    a, b, _, _ = two
    assert hooks.quit_block(a) is None
    _declare(a, b, _clock)
    assert hooks.quit_block(a) == "fight.duel.no_quit"
    registries.unregister_module("pachimud.extras.challenge")  # spenta: nessun comando, il PKILL e l'uscita seguono il nucleo
    assert "challenge" not in COMMANDS and hooks.quit_block(a) is None and hooks.pvp_error(a, b) == "fight.pvp.no_pkill"
    assert not [f for ls in events._listeners.values() for f in ls if f.__module__.startswith("pachimud.extras.challenge")]
    events.emit("second", a.srv)
