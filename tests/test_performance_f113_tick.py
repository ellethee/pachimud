"""F11.3, prestazioni: salvataggio periodico a blocchi in un task a parte e GMCP a scaglioni."""

import asyncio
from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud.config.schema.pachimud import PerformanceConfig
from pachimud.server.tick import Ticker


def _ticker(players: dict[int, Any], linkdead: dict[str, Any] | None = None, **perf: Any) -> Ticker:
    """Un `Ticker` su un server finto, con la sezione `performance:` indicata."""
    cfg = NS(pulse_tick=240, pulse_save=1200, pulse_zone=240, pulse_violence=16, pulse_mobile=30, pulse_ms=250, secs_per_mud_hour=75,
             performance=PerformanceConfig(**perf))
    return Ticker(NS(cfg=cfg, pcs=players, linkdead=linkdead or {}, expire_linkdead=lambda: None))  # type: ignore[arg-type]


class _Char:
    """Un personaggio che registra quanti salvataggi sono in corso insieme."""

    running = 0
    peak = 0

    def __init__(self, name: str, delay: float = 0.01, fail: bool = False) -> None:
        self.name, self.delay, self.fail, self.saved = name, delay, fail, False

    async def save_if_dirty(self) -> bool:
        _Char.running += 1
        _Char.peak = max(_Char.peak, _Char.running)
        try:
            await asyncio.sleep(self.delay)
            if self.fail:
                raise RuntimeError("db")
            self.saved = True
            return True
        finally:
            _Char.running -= 1


async def _noop() -> list[str]:
    return []  # `objectives.flush`: nessun account non salvato


def test_il_salvataggio_periodico_e_a_blocchi_in_un_task_a_parte_e_include_i_link_dead(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        monkeypatch.setattr("pachimud.objectives.flush", _noop)
        _Char.running = _Char.peak = 0
        pcs = {i: NS(character=_Char(f"p{i}")) for i in range(10)}
        pcs[99] = NS(character=_Char("rotto", fail=True))  # un salvataggio fallito non ferma gli altri
        dead = _Char("dead")
        ticker = _ticker(pcs, {"dead": (dead, 0.0)}, save_concurrency=3)
        await ticker.save_characters()
        task = ticker._save_task
        assert task is not None and not task.done()  # l'handler e' tornato subito
        await ticker.save_characters()  # il giro e' ancora in corso: non ne parte un altro
        assert ticker._save_task is task
        await task
        assert 1 < _Char.peak <= 3
        assert all(p.character.saved for k, p in pcs.items() if k != 99) and dead.saved

    asyncio.run(run())


def test_un_salvataggio_lento_scade(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        monkeypatch.setattr("pachimud.objectives.flush", _noop)
        slow, quick = _Char("lento", delay=5), _Char("svelto", delay=0)
        ticker = _ticker({1: NS(character=slow), 2: NS(character=quick)}, save_timeout=0.05)
        await ticker.save_characters()
        assert ticker._save_task is not None
        await ticker._save_task
        assert quick.saved and not slow.saved

    asyncio.run(run())


def test_il_gmcp_va_a_scaglioni_a_rotazione(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        current: list[int] = []
        monkeypatch.setattr("pachimud.server.gmcp.italian.sync", lambda p: current.append(p.n))
        ticker = _ticker({i: NS(n=i, gmcp_italian=True) for i in range(8)})  # 4 scaglioni: un giro a ogni pulse
        assert ticker.gmcp_every == 1 and ticker.gmcp_slices == 4
        seen: list[list[int]] = []
        for pulse in range(1, 9):
            ticker.pulse = pulse
            current.clear()
            await ticker.gmcp()
            seen.append(sorted(current))
        assert all(len(s) == 2 for s in seen)  # 1/4 dei giocatori per pulse
        assert sorted(sum(seen[:4], [])) == list(range(8))  # in un secondo li vede tutti, una volta sola
        assert seen[:4] == seen[4:]

    asyncio.run(run())


def test_con_uno_scaglione_il_gmcp_e_come_prima(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        current: list[int] = []
        monkeypatch.setattr("pachimud.server.gmcp.italian.sync", lambda p: current.append(p.n))
        ticker = _ticker({i: NS(n=i, gmcp_italian=True) for i in range(5)}, gmcp_slices=1)
        assert ticker.gmcp_every == 4
        ticker.pulse = 4
        await ticker.gmcp()
        assert sorted(current) == [0, 1, 2, 3, 4]

    asyncio.run(run())


def test_le_raccolte_del_gc_si_misurano_nei_tempi_del_ticker() -> None:
    """F12.12C: `gc` in `Ticker.timings` conta le raccolte dalla generazione 1 in su (le pause lunghe del loop), non quelle della 0."""
    from collections import defaultdict
    from pachimud.server.tick import Timing

    ticker = Ticker.__new__(Ticker)
    ticker.timings = defaultdict(Timing)
    ticker._gc_started = 0.0
    for generation in (0, 1, 2):
        ticker._on_gc("start", {"generation": generation})
        ticker._on_gc("stop", {"generation": generation})
    assert ticker.timings["gc"].count == 2 and ticker.timings["gc"].max >= 0


def test_il_congelamento_del_gc_e_acceso_di_serie() -> None:
    assert PerformanceConfig().gc_freeze is True
