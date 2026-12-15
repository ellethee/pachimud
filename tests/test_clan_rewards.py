"""`extras/clan/rewards.py`: gloria e diario di fine evento (giostre, guerre, spedizioni)."""

import asyncio
from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud.extras.clan import rewards, service


def _fake_clans(monkeypatch: pytest.MonkeyPatch, clan: Any) -> list[tuple]:
    """Sostituisce i tre accessi al DB del servizio dei clan e ritorna il registro delle chiamate."""
    calls: list[tuple] = []

    async def by_tag(srv: Any, tag: str) -> Any:
        return clan

    async def glory(srv: Any, c: Any, delta: int) -> int:
        calls.append(("glory", delta))
        return delta

    async def diary(srv: Any, clan_id: int, text: str) -> None:
        calls.append(("diary", text))

    monkeypatch.setattr(service, "clan_by_tag", by_tag)
    monkeypatch.setattr(service, "add_glory", glory)
    monkeypatch.setattr(service, "diary_add", diary)
    return calls


def test_award_gives_glory_and_a_diary_note(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake_clans(monkeypatch, NS(id=1))
    asyncio.run(rewards.award(None, "abc", 10, "vinto"))
    assert calls == [("glory", 10), ("diary", "vinto")]


def test_award_with_zero_delta_only_writes_the_diary(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake_clans(monkeypatch, NS(id=1))
    asyncio.run(rewards.award(None, "abc", 0, "pari"))
    assert calls == [("diary", "pari")]


def test_award_to_a_disbanded_clan_does_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake_clans(monkeypatch, None)
    asyncio.run(rewards.award(None, "abc", 10, "x"))
    assert calls == []


def test_spawn_logs_a_failure_with_its_label(caplog: pytest.LogCaptureFixture) -> None:
    async def boom() -> None:
        raise RuntimeError("giu")

    async def run() -> None:
        rewards.spawn(boom(), "etichetta di prova")
        await asyncio.sleep(0)
        await asyncio.sleep(0)

    asyncio.run(run())
    assert "etichetta di prova" in caplog.text
