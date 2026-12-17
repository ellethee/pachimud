"""Estensione `pachimud.extras.dragonlore`: draghi uccisi, studio dal saggio, resistenza ai soffi, obiettivo ALITO PESANTE."""

import importlib
from collections.abc import Iterator
from fakes import NS
from typing import Any, cast

import pytest

from pachimud import objectives, registries
from pachimud.character.character import Character
from pachimud.extras.dragonlore.balance import balance
from pachimud.extras import dragonlore as extension_module
from pachimud.extras.dragonlore import service
from pachimud.fight import breath


@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima."""
    snap = registries.snapshot()
    for name in ("commands", "specs"):
        importlib.reload(importlib.import_module(f"pachimud.extras.dragonlore.{name}"))
    extension_module.register()
    yield
    registries.restore(snap)


def _pc(gold: int = 10000) -> Character:
    """Un personaggio con lo stato dell'estensione."""
    c = Character(name="Bo", hit_points_current=10, hit_points_max=10, gold=gold, player=cast(Any, NS()))
    c.ext = {"dragonlore": NS(slain=0, aware=False)}  # type: ignore[assignment]
    return c


def test_si_contano_i_draghi_e_serve_aver_ucciso() -> None:
    c = _pc()
    service.on_kill(c, NS(race_def=NS(dragon=False)))
    assert c.ext["dragonlore"].slain == 0 and service.learn(c) == "no_kill"
    service.on_kill(c, NS(race_def=NS(dragon=True)))
    assert c.ext["dragonlore"].slain == 1


def test_studio_costa_e_si_fa_una_volta(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    monkeypatch.setattr(objectives, "once", lambda ch, counter, key=None: seen.append(counter))
    c = _pc(gold=100)
    c.ext["dragonlore"].slain = 1
    assert service.learn(c) == "no_gold"
    c.gold = 6000
    assert service.learn(c) == "ok" and c.gold == 1000 and service.is_aware(c)
    assert service.learn(c) == "already" and seen == ["dragon_awareness"]


def test_i_consapevoli_resistono_ai_soffi() -> None:
    c = _pc()
    assert breath._RESISTANCES  # registrata dall'estensione
    assert service.resistance(c, "fire") == 0
    c.ext["dragonlore"].aware = True
    assert service.resistance(c, "fire") == balance.reduction


def test_solo_i_consapevoli_sono_avvisati_del_soffio() -> None:
    said: list[str] = []
    dragon = NS(name="Drago")
    victim = NS(ext={"dragonlore": NS(aware=False)}, tell=said.append, t=lambda key, **kw: f"{key} {kw['name']}")
    assert service.warn in breath._WARNINGS.values()  # registrata dall'estensione
    service.warn(dragon, victim)
    assert said == []
    victim.ext["dragonlore"].aware = True
    service.warn(dragon, victim)
    assert said == ["commands.dragonlore.warning Drago"]


def test_obiettivo_cablato() -> None:
    obj = next(o for o in objectives.OBJECTIVES if o.counter == "dragon_awareness")
    assert obj.target == 1
