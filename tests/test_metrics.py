"""Metriche del server in memoria (`server/metrics.py`, docs/osservabilita.md): istantanea, riga del log, errori dei comandi senza
inondare gli immortali, contatori dei salvataggi."""

import logging
from contextlib import asynccontextmanager
from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud.character.character import Character
from pachimud.server import metrics
from pachimud.server.metrics import METRICS, log_line, rss_mb, snapshot
from pachimud.server.tick import BUDGET_MS, Timing


def _srv(**kw: Any) -> Any:
    """Un server finto con cio' che le metriche leggono."""
    return NS(**{"started_at": 0.0, "pcs": {}, "linkdead": {}, **kw})


def test_snapshot_without_ticker_or_saves_says_not_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(METRICS, "last_save", 0.0)
    monkeypatch.setattr(metrics.time, "time", lambda: 3725.0)
    s = snapshot(_srv(pcs={1: None, 2: None}, linkdead={"Bo": None}))
    assert s["uptime_s"] == 3725 and s["players"] == 2 and s["linkdead"] == 1 and s["peak_players"] >= 2
    assert s["pulse_p95_ms"] is s["lag_p95_ms"] is s["last_save_age_s"] is None and s["slow_pulses"] == 0
    line = log_line(_srv())
    assert line.startswith("uptime_s=3725 players=0 linkdead=0 ") and " last_save_age_s=- " in line and " pulse_p95_ms=- " in line


def test_snapshot_reads_the_ticker_timings_and_the_counters(monkeypatch: pytest.MonkeyPatch) -> None:
    pulse, lag = Timing(), Timing()
    for ms in (1.0, 2.0, BUDGET_MS + 1):
        pulse.add(ms)
    lag.add(4.0)
    monkeypatch.setattr(METRICS, "last_save", 90.0)
    monkeypatch.setattr(METRICS, "commands", 41)
    monkeypatch.setattr(metrics.time, "time", lambda: 100.0)
    s = snapshot(_srv(ticker=NS(timings={"pulse": pulse, "lag": lag})))
    assert s["pulse_p95_ms"] == 2.0 and s["lag_p95_ms"] == 4.0 and s["slow_pulses"] == 1
    assert s["last_save_age_s"] == 10 and s["commands"] == 41


def test_rss_is_read_from_proc() -> None:
    rss = rss_mb()
    assert rss is None or 10 < rss < 100_000


def test_a_failing_command_is_logged_with_traceback_and_alerts_the_immortals_once_a_minute(
        monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    sent: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr("pachimud.server.announce.announce", lambda srv, key, **kw: sent.append((key, kw)))
    monkeypatch.setattr(METRICS, "alerted_at", float("-inf"))
    monkeypatch.setattr(METRICS, "command_errors", 0)
    clock = [1000.0]
    monkeypatch.setattr(metrics.time, "monotonic", lambda: clock[0])
    with caplog.at_level(logging.ERROR, logger="pachimud.server.metrics"):
        for _ in range(3):
            try:
                raise RuntimeError("guasto")
            except RuntimeError:
                METRICS.command_failed(_srv(), "kick", "Ann")
            clock[0] += 20
        try:
            raise RuntimeError("guasto")
        except RuntimeError:
            METRICS.command_failed(_srv(), "bash", "Bob")  # 60 s dopo il primo: un altro avviso
    assert METRICS.command_errors == 4
    assert sent == [("server.command_error", {"immortals": True, "command": "kick", "name": "Ann", "errors": 1}),
                    ("server.command_error", {"immortals": True, "command": "bash", "name": "Bob", "errors": 4})]
    assert [r.getMessage() for r in caplog.records] == ["Comando kick fallito per Ann"] * 3 + ["Comando bash fallito per Bob"]
    assert all(r.exc_info for r in caplog.records)


async def test_character_saves_are_counted(monkeypatch: pytest.MonkeyPatch) -> None:
    @asynccontextmanager
    async def broken_session():
        raise OSError("database caduto")
        yield

    monkeypatch.setattr("pachimud.character.character.get_server", lambda: NS(get_session=broken_session))
    saves, failures = METRICS.saves, METRICS.save_failures
    with pytest.raises(OSError):
        await Character(name="Ann").save_to_db()
    assert (METRICS.saves, METRICS.save_failures) == (saves, failures + 1)
