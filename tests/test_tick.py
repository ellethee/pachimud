from typing import Any, cast
import asyncio
from types import SimpleNamespace as NS

import pytest

from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.character.regen import tick_character
from pachimud.config.schema.pachimud import PerformanceConfig
from pachimud.server.tick import Ticker


def make_char(**kw) -> Character:
    base = dict(hit_points_current=50, hit_points_max=100, mana_current=10, mana_max=100)
    return Character(**{**base, **kw})


def test_regen_per_posizione_e_cap():
    stand, sleep = make_char(), make_char(position=Position.SLEEPING)
    tick_character(stand)
    tick_character(sleep)
    assert stand.hit_points_current == 60 and sleep.hit_points_current == 70
    full = make_char(hit_points_current=99)
    tick_character(full)
    assert full.hit_points_current == 100


def test_no_regain_blocca_il_recupero():
    room = NS(flags=["NO_REGAIN"], heal_rate=100, mana_rate=100)
    c = make_char()
    tick_character(c, cast(Any, room))
    assert c.hit_points_current == 50 and c.mana_current == 10


def test_veleno_scala_ticks():
    c = make_char(hit_points_current=10, poison_ticks=1)
    msgs = tick_character(c)
    assert c.poison_ticks == 0
    assert "tick.poison_gone" in msgs


def test_veleno_uccide():
    c = make_char(hit_points_current=1, poison_ticks=3)
    msgs = tick_character(c)
    assert msgs == ["tick.poison_burn"]
    # un giocatore rinasce, guarito; fino al livello 20 a meta' dei PF massimi (oltre, con 1 PF)
    assert not c.is_dead and c.hit_points_current == c.hit_points_max // 2 and c.poison_ticks == 0


def test_fame_sete():
    c = make_char(hunger=1, thirst=-1)
    assert "tick.hungry" in tick_character(c)
    assert c.hunger == 0 and c.thirst == -1


def test_dirty():
    c = make_char()
    c.dirty = False
    c.gold = 5
    assert c.dirty


async def test_ticker_salva_solo_i_dirty_e_sopravvive_agli_errori():
    saved: list[int] = []

    class C:
        def __init__(self, dirty: bool):
            self.dirty = dirty

        async def save_if_dirty(self):
            if self.dirty:
                saved.append(1)

    srv = NS(
        cfg=NS(pulse_ms=5, pulse_tick=1000, pulse_save=2, pulse_zone=1000, pulse_violence=1000, pulse_mobile=1000, secs_per_mud_hour=75, performance=PerformanceConfig()),
        linkdead={},
        pcs={1: NS(character=C(True)), 2: NS(character=C(False)), 3: NS(character=None)},
        zone_manager=NS(rooms={}),
        expire_linkdead=lambda: None,
    )
    ticker = Ticker(cast(Any, srv))

    async def boom():
        raise RuntimeError("x")

    ticker.on_pulse(1, boom)
    task = asyncio.create_task(ticker.run())
    await asyncio.sleep(0.15)
    task.cancel()
    assert len(saved) >= 3
    # le durate dei pulse (livectl `perf.stats`): anche un handler che fallisce e il giro di salvataggio
    assert {"lag", "pulse", "boom", "save_characters", "save_round"} <= set(ticker.timings)
    assert ticker.timings["pulse"].count >= 10 and ticker.timings["pulse"].summary()["max_ms"] >= 0


def test_timing_media_p95_e_budget() -> None:
    from pachimud.server.tick import BUDGET_MS, WINDOW, Timing

    t = Timing()
    assert t.summary() == {"count": 0, "mean_ms": 0.0, "p95_ms": 0.0, "max_ms": 0.0, "over_budget": 0}
    for ms in range(1, 101):
        t.add(float(ms))
    t.add(BUDGET_MS + 900)
    s = t.summary()
    assert s["count"] == 101 and s["max_ms"] == BUDGET_MS + 900 and s["over_budget"] == 51  # 51..100 e il picco
    assert s["p95_ms"] == 96.0 and s["mean_ms"] == round((5050 + BUDGET_MS + 900) / 101, 3)
    for _ in range(WINDOW):  # il p95 guarda solo gli ultimi WINDOW campioni; conteggi e massimo restano dall'avvio
        t.add(1.0)
    assert t.summary()["p95_ms"] == 1.0 and t.summary()["max_ms"] == BUDGET_MS + 900


@pytest.mark.asyncio
async def test_il_ticker_fa_tick_anche_ai_link_dead():
    """Un link dead resta in `character_list`: veleno e rigenerazione continuano."""
    c = make_char(hit_points_current=10, poison_ticks=3, poison_strength=2, strength=10)
    c.player = None  # type: ignore[assignment]
    srv = NS(cfg=NS(pulse_ms=5, pulse_tick=1000, pulse_save=1000, pulse_zone=1000, pulse_violence=1000, pulse_mobile=1000, secs_per_mud_hour=75, performance=PerformanceConfig()), mobs={}, pcs={},
             linkdead={"Bo": (c, 0.0)}, zone_manager=NS(rooms={}), expire_linkdead=lambda: None)
    await Ticker(cast(Any, srv)).tick_characters()
    assert c.poison_ticks == 2


def test_un_mob_rotto_non_ferma_il_tick_degli_altri(monkeypatch, caplog) -> None:
    import asyncio
    from types import SimpleNamespace

    from pachimud.server import tick as tick_module

    ticked: list[str] = []

    def fake_tick_mob(mob) -> None:
        if mob == "rotto":
            raise RuntimeError("mob rotto")
        ticked.append(mob)

    monkeypatch.setattr(tick_module, "tick_mob", fake_tick_mob)
    monkeypatch.setattr(tick_module, "decay_all", lambda *a: None)
    srv = SimpleNamespace(mobs={1: "rotto", 2: "sano"}, pcs={}, linkdead={}, zone_manager=SimpleNamespace(rooms={}))
    asyncio.run(tick_module.Ticker.tick_characters(SimpleNamespace(server=srv)))  # type: ignore[arg-type]
    assert ticked == ["sano"] and "mob rotto" in caplog.text
