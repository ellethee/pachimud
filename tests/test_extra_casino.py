"""Estensione `pachimud.extras.casino`: rulli, premi, jackpot progressivo, RTP, comando `play` e obiettivo GAMBLER."""

import importlib
from collections.abc import Iterator
from types import SimpleNamespace as NS
from typing import Any, cast

import pytest

from pachimud import objectives, registries
from pachimud.character.character import Character
from pachimud.command.registry import COMMANDS
from pachimud.extras import casino as extension_module
from pachimud.extras.casino import service


@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """Estensione accesa per il test, montepremi azzerato; a fine test i registri tornano come prima."""
    snap = registries.snapshot()
    for name in ("commands", "specs"):
        importlib.reload(importlib.import_module(f"pachimud.extras.casino.{name}"))
    extension_module.register()
    service.reset_pool()
    yield
    service.reset_pool()
    service.RNG = __import__("random").Random()
    registries.restore(snap)


class Fixed:
    """Finto `random.Random`: `choices` ritorna i tre simboli dati."""

    def __init__(self, *reels: str) -> None:
        self.reels = list(reels)

    def choices(self, population: Any, weights: Any = None, k: int = 1) -> list[str]:
        return self.reels


def _pg(room: Any, gold: int = 1000) -> tuple[Character, list[str]]:
    said: list[str] = []
    pl = type("Pl", (), {"language": "en", "t": lambda s, k, **a: k + "".join(f" {v}" for v in a.values()), "send_message": said.append,
                         "tell": lambda s, *lines: said.extend(lines)})()
    c = Character(srv=cast(Any, NS(cfg=NS(extension_settings={}), room=lambda vnum: room)), name="Bo", hit_points_current=10, hit_points_max=10, gold=gold, player=cast(Any, pl))
    c.room = room
    return c, said


def test_rtp_is_below_one_and_declared() -> None:
    rtp = service.expected_return(service.Settings())
    assert 0.8 < rtp < 1.0, rtp  # il banco ha il vantaggio (docs/casa-da-gioco.md: circa 86,9%)


def test_prizes() -> None:
    cfg = service.Settings()
    assert service.prize(["cherry"] * 3, 10, cfg) == (40, False)
    assert service.prize(["cherry", "cherry", "bar"], 10, cfg) == (10, False)
    assert service.prize(["cherry", "bar", "lemon"], 10, cfg) == (0, False)
    assert service.prize(["seven"] * 3, 10, cfg) == (cfg.jackpot_seed, True)


def test_play_grows_the_pool_and_jackpot_resets_it_and_counts(fake_world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    _, room, _ = fake_world
    room.spec = "casa_da_gioco"
    c, said = _pg(room)
    added: list[str] = []
    monkeypatch.setattr(objectives, "add", lambda ch, counter, *a, **k: added.append(counter))
    service.RNG = cast(Any, Fixed("bar", "lemon", "bell"))
    COMMANDS["play"](c, "100")
    assert c.gold == 900 and service.pool(service.Settings()) == 510 and not added
    service.RNG = cast(Any, Fixed("seven", "seven", "seven"))
    COMMANDS["play"](c, "100")
    assert c.gold == 900 - 100 + 520 and service.pool(service.Settings()) == 500 and added == ["jackpots"]
    assert "play.jackpot" in said[-2]


def test_play_checks(fake_world: Any) -> None:
    _, room, _ = fake_world
    c, said = _pg(room)
    COMMANDS["play"](c)
    assert "errors.not_here" in said[-1]
    room.spec = "casa_da_gioco"
    for arg, err in (("5", "limits"), ("5000", "limits"), ("x", "usage")):
        COMMANDS["play"](c, arg)
        assert f"errors.{err}" in said[-1]
    c.gold = 20
    COMMANDS["play"](c, "50")
    assert "errors.poor" in said[-1] and c.gold == 20


def test_objective_is_wired() -> None:
    o = next(o for o in objectives.OBJECTIVES if o.id == "gambler")
    assert o.counter == "jackpots" and o.target == 1
