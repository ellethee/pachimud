"""Stato delle quest di un personaggio (avvio, avanzamento, completamento, leggende) e sua persistenza su un DB di prova."""

import sqlite3
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud.database import migrate
from pachimud.quest import state
from pachimud.quest.registry import QuestBook
from pachimud.quest.schema import LoaderQuest, LoaderQuestsFile

from test_leveling import make


def _book(*quests: dict[str, Any]) -> QuestBook:
    book = QuestBook()
    book.add(LoaderQuestsFile.model_validate({"quests": list(quests)}))
    return book


def _quest(qid: str = "q", **kw: Any) -> dict[str, Any]:
    return {"id": qid, "name": qid.upper(), "objectives": [{"id": "k", "type": "kill", "mob": 7, "count": 2}], **kw}


def _ch(*quests: dict[str, Any]) -> tuple[Any, list[str]]:
    """Un personaggio vero con un registro di quest finto e un server minimo che crea oggetti."""
    ch, said = make("human", "warrior")
    ch.srv = NS(quest_book=_book(*quests), object_manager=NS(get_new_instance=lambda vnum: NS(vnum=vnum, short_description=f"oggetto {vnum}")))  # type: ignore[assignment]
    return ch, said


def test_start_checks_requirements_and_rejects_double_start() -> None:
    ch, said = _ch(_quest("a", requires={"level": 5, "classes": ["mage"]}), _quest("b", requires={"quests": ["c"]}), _quest("c"))
    book = ch.srv.quest_book.quests  # type: ignore[union-attr]
    assert state.start_error(ch, book["a"]) == "level"
    ch.set_class_level("warrior", 5)
    assert state.start_error(ch, book["a"]) == "class"
    assert state.start_error(ch, book["b"]) == "quests"
    assert state.start(ch, book["c"]) and state.state_of(ch, "c") == state.ACTIVE and said[-1] == "quest.started"
    assert state.start_error(ch, book["c"]) == "already_active" and not state.start(ch, book["c"])


def test_kill_progress_ready_and_complete_with_rewards_only_the_first_time(monkeypatch: pytest.MonkeyPatch) -> None:
    ch, said = _ch(_quest(rewards={"gold": 10, "experience": 0, "objects": [5]}))
    quest = ch.srv.quest_book.quests["q"]
    state.start(ch, quest)
    victim = NS(vnum=7)
    ch.grouped = False
    for _ in range(2):
        state.on_kill(ch, victim)
    state.on_kill(ch, NS(vnum=99))  # un altro mob non conta
    assert state.state_of(ch, "q") == state.READY and "quest.ready" in said
    gold = ch.gold
    assert state.complete(ch, quest) and state.state_of(ch, "q") == state.DONE
    assert ch.gold == gold + 10 and [o.vnum for o in ch.inventory] == [5] and ch.quests["done"]["q"]["count"] == 1
    state.start(ch, quest)  # si puo' rigiocare, ma il premio c'e' solo la prima volta
    state.on_kill(ch, victim)
    state.on_kill(ch, victim)
    state.complete(ch, quest)
    assert ch.gold == gold + 10 and ch.quests["done"]["q"]["count"] == 2


def test_repeat_rewards_and_auto_complete() -> None:
    ch, _ = _ch(_quest(rewards={"gold": 10}, repeat_rewards=True, auto_complete=True, objectives=[{"id": "v", "type": "visit", "room": 3}]))
    quest = ch.srv.quest_book.quests["q"]
    gold = ch.gold
    for _ in range(2):
        state.start(ch, quest)
        state.on_enter(ch, NS(vnum=4))  # un'altra stanza non conta
        assert state.state_of(ch, "q") == state.ACTIVE
        state.on_enter(ch, NS(vnum=3))
    assert state.state_of(ch, "q") == state.DONE and ch.gold == gold + 20


def test_bring_checks_inventory_and_consume_removes_it() -> None:
    ch, _ = _ch(_quest(objectives=[{"id": "b", "type": "bring", "object": 9, "count": 2, "consume": True}]))
    quest = ch.srv.quest_book.quests["q"]
    state.start(ch, quest)
    assert not state.complete(ch, quest)
    ch.inventory.extend([NS(vnum=9), NS(vnum=9), NS(vnum=8)])
    assert state.state_of(ch, "q") == state.READY and state.complete(ch, quest)
    assert [o.vnum for o in ch.inventory] == [8]


def test_talk_objective_advances_only_with_advance_and_abandon_clears() -> None:
    ch, _ = _ch(_quest(objectives=[{"id": "t", "type": "talk", "mob": 1}, {"id": "d", "type": "deliver", "mob": 1, "object": 2}]))
    quest = ch.srv.quest_book.quests["q"]
    state.start(ch, quest)
    assert state.advance(ch, quest, "t") and not state.advance(ch, quest, "t") and not state.advance(ch, quest, "nope")
    assert state.state_of(ch, "q") == state.ACTIVE
    assert state.advance(ch, quest, "d") and state.state_of(ch, "q") == state.READY
    assert state.abandon(ch, quest) and state.state_of(ch, "q") == state.NONE and not state.abandon(ch, quest)


def test_legend_needs_every_quest_and_survives_decay() -> None:
    ch, said = _ch(_quest("a", objectives=[{"id": "t", "type": "talk", "mob": 1}], auto_complete=True), _quest("b", legend=False))
    for qid in ("a",):
        quest = ch.srv.quest_book.quests[qid]
        state.start(ch, quest)
        state.advance(ch, quest, "t")
    assert state.is_legend(ch) and ch.quests["legend"] and "quest.legend" in said  # `b` non conta: legend=false
    ch.srv.quest_book = _book(_quest("a"), _quest("n"))  # esce una quest nuova: decade, ma resta "stata leggenda"
    assert not state.is_legend(ch) and ch.quests["legend"]


def test_state_is_persisted_in_the_database(tmp_path: Path) -> None:
    """Le colonne `quests` e `missions` nascono con la migrazione e un personaggio le riporta uguali (DB di prova, SQLite)."""
    url = f"sqlite+aiosqlite:///{tmp_path / 'q.db'}"
    migrate.init(url)
    con = sqlite3.connect(tmp_path / "q.db")
    cols = {r[1] for r in con.execute("pragma table_info(player_character)")}
    assert {"quests", "missions"} <= cols
    con.close()
    import asyncio

    from sqlalchemy import select

    from pachimud.account.models import Account
    from pachimud.character.models import PlayerCharacter
    from pachimud.database.database import create_engine, create_session_factory

    async def roundtrip() -> tuple[dict, dict]:
        engine = create_engine(url)
        try:
            factory = create_session_factory(engine)
            async with factory() as session:
                acc = Account(username="a", password_hash="x")
                session.add(acc)
                await session.flush()
                session.add(PlayerCharacter(account_id=acc.id, name="Bo", hit_points_current=1, hit_points_max=1, sex=1, class_id="warrior", race_id="human",
                                            strength=10, dexterity=10, constitution=10, intelligence=10, wisdom=10, charisma=10, mana_current=1, mana_max=1,
                                            quests={"done": {"q": {"count": 2, "last": 1.5}}}, missions={"points": 40}))
                await session.commit()
            async with factory() as session:
                row = (await session.execute(select(PlayerCharacter))).scalar_one()
                return row.quests, row.missions
        finally:
            await engine.dispose()

    assert asyncio.run(roundtrip()) == ({"done": {"q": {"count": 2, "last": 1.5}}}, {"points": 40})


def test_migration_adds_empty_state_to_existing_characters(db_url: str) -> None:
    from alembic import command

    from testdb import columns, old_character, rows, run_on_db

    old_character(db_url, "b5d9e1f3a7c2", class_id="warrior", position="STANDING")
    migrate.upgrade(db_url)
    assert rows(db_url, "select quests, missions from player_character") == [{"quests": {}, "missions": {}}]
    command.downgrade(migrate.alembic_config(db_url), "b5d9e1f3a7c2")
    assert "quests" not in run_on_db(db_url, lambda conn: columns(conn, "player_character"))
