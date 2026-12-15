"""Obiettivi di profilo (F10.11 E1, manuale 12): catalogo, contatori sull'account, completamento, arena, comando, DB di prova."""

import asyncio
import sqlite3
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any, cast

import pytest

from pachimud import objectives
from pachimud.account.models import Account
from pachimud.character.character import Character
from pachimud.command import objectives as cmd
from pachimud.database import migrate
from pachimud.objectives import service as svc
from pachimud.objectives.catalog import BY_ID, OBJECTIVES


def _pg(name: str = "Bo", account: Any = None, room: Any = None) -> tuple[Character, list[str]]:
    said: list[str] = []
    account = account if account is not None else Account(username="u", password_hash="x")
    account.id = account.id or 1
    pl = type("Pl", (), {"language": "en", "t": lambda s, k, **a: k, "send_message": said.append, "tell": lambda s, *lines: said.extend(lines), "account": account})()
    rooms: dict[int, Any] = {}
    c = Character(srv=cast(Any, NS(pcs={}, room=lambda v: rooms[v])), name=name, hit_points_current=1, hit_points_max=1, player=cast(Any, pl))
    c.room = rooms.setdefault(1, room or NS(vnum=1, flags=[], is_void=False, characters_present=[]))
    return c, said


@pytest.fixture(autouse=True)
def _clean() -> None:
    svc.DIRTY.clear()


def test_catalog_has_the_49_objectives_of_the_manual() -> None:
    assert len(OBJECTIVES) == 49 and len(BY_ID) == 49
    assert all(o.target for o in OBJECTIVES if o.counter) and all(o.reward for o in OBJECTIVES if o.target)  # ogni obiettivo misurato ha traguardo e ricompensa
    assert sorted(o.id for o in OBJECTIVES if not o.counter) == ["alito_pesante", "assistente_fabbro", "duro_e_puro", "gambler", "guardiano_dimensionale", "mastro_ricercatore", "peter_pan", "sperimentatore"]  # i sistemi che li producono non ci sono ancora


def test_every_objective_has_name_and_description_in_both_languages() -> None:
    import yaml

    from pachimud.config.paths import PACKAGED_DEFINITIONS

    for lang in ("it", "en"):
        items = yaml.safe_load((PACKAGED_DEFINITIONS / "locales" / lang / "objectives.yaml").read_text(encoding="utf-8"))["objectives"]["items"]
        assert set(items) == set(BY_ID) and all(v["name"] and v["desc"] for v in items.values())


def test_counters_are_shared_by_the_whole_profile_and_complete_at_the_target() -> None:
    a, said = _pg("Uno")
    b, _ = _pg("Due", account=a.player.account)  # type: ignore[union-attr]
    objectives.add(a, "legend")
    objectives.add(b, "zone_quests", 49)
    assert "legend" in svc.data(a.player.account)["counters"] and any(s.startswith("objectives.completed") for s in said)  # type: ignore[union-attr]
    objectives.add(a, "zone_quests")
    assert svc.data(b.player.account)["done"].keys() == {"leggenda", "avventuriero"}  # type: ignore[union-attr]
    assert svc.level(BY_ID["avventuriero"], 50) == 5 and svc.level(BY_ID["avventuriero"], 49) == 0
    assert svc.DIRTY  # da salvare


def test_once_counts_each_character_one_time() -> None:
    a, _ = _pg("Uno")
    b, _ = _pg("Due", account=a.player.account)  # type: ignore[union-attr]
    for c in (a, a, b):
        objectives.once(c, "adept_characters")
    assert svc.data(a.player.account)["counters"]["adept_characters"] == 2  # type: ignore[union-attr]


def test_arena_actions_do_not_count_except_a_duel_win() -> None:
    a, _ = _pg("Uno", room=NS(vnum=1, flags=["ARENA"], is_void=False, characters_present=[]))
    objectives.add(a, "adept_kills")
    objectives.add(a, "duel_wins", arena_ok=True)
    assert svc.data(a.player.account)["counters"] == {"duel_wins": 1}  # type: ignore[union-attr]


def test_a_character_without_account_is_ignored() -> None:
    c = Character(srv=cast(Any, NS()), name="Mob")
    objectives.add(c, "missions")
    objectives.once(c, "legend")


def test_command_lists_and_compares() -> None:
    a, said = _pg("Uno")
    b, _ = _pg("Due", account=Account(username="v", password_hash="x"))
    a.srv.pcs = {"Due": NS(character=b)}  # type: ignore[union-attr]
    objectives.add(a, "adept_kills", 3)  # senza traguardo: niente avviso di completamento prima dell'elenco
    cmd.objectives_cmd(a)
    assert said[0].startswith("commands.objectives.objectives.header") and len(said) == 1 + 2 * 49  # una riga per l'obiettivo e la descrizione
    cmd.objectives_cmd(a, "Due")
    assert len(said) > 50 and said[-1].startswith("commands.objectives.objectives.compare")
    cmd.objectives_cmd(a, "rari")
    assert said[-1].startswith("commands.objectives.objectives.unavailable")
    cmd.objectives_cmd(a, "Nessuno")
    assert said[-1].startswith("commands.objectives.objectives.nobody")


def test_objectives_column_survives_a_roundtrip_in_a_test_database(tmp_path: Path) -> None:
    url = f"sqlite+aiosqlite:///{tmp_path / 'o.db'}"
    migrate.init(url)
    con = sqlite3.connect(tmp_path / "o.db")
    assert "objectives" in {r[1] for r in con.execute("pragma table_info(account)")}
    con.close()

    from sqlalchemy import select

    from pachimud.database.database import create_engine, create_session_factory

    async def roundtrip() -> dict:
        engine = create_engine(url)
        try:
            factory = create_session_factory(engine)
            async with factory() as session:
                session.add(Account(username="a", password_hash="x", objectives={"counters": {"missions": 2}, "seen": {}, "done": {}}))
                await session.commit()
            async with factory() as session:
                return (await session.execute(select(Account))).scalar_one().objectives
        finally:
            await engine.dispose()

    assert asyncio.run(roundtrip())["counters"] == {"missions": 2}


def test_old_database_gets_the_column_and_can_go_back(db_url: str) -> None:
    from alembic import command

    from testdb import columns, insert_row, rows, run_on_db

    command.upgrade(migrate.alembic_config(db_url), "e2c9b8d4f302")
    run_on_db(db_url, lambda conn: insert_row(conn, "account", username="vecchio"))
    migrate.upgrade(db_url)
    assert rows(db_url, "select objectives from account") == [{"objectives": {}}]
    command.downgrade(migrate.alembic_config(db_url), "e2c9b8d4f302")
    assert "objectives" not in run_on_db(db_url, lambda conn: columns(conn, "account"))


def test_a_cancelled_flush_keeps_the_accounts_to_save(monkeypatch: pytest.MonkeyPatch) -> None:
    """Il salvataggio periodico annullato all'arresto mentre scrive: gli account restano da salvare (li scrive l'arresto)."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def stuck():  # il database non risponde
        await asyncio.sleep(10)
        yield None

    monkeypatch.setattr(svc, "get_server", lambda: NS(get_session=stuck))
    first, second = Account(username="a", password_hash="x"), Account(username="b", password_hash="x")
    svc.DIRTY.update({1: first, 2: second})

    async def scenario() -> None:
        task = asyncio.create_task(svc.flush())
        await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())
    assert svc.DIRTY == {1: first, 2: second}


def test_command_keys_exist_in_the_real_italian_catalog() -> None:
    """Le chiavi del comando devono esistere davvero (il traduttore finto dei test restituisce la chiave e non lo vede)."""
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.i18n.translator import Translator

    t = Translator.load([PACKAGED_DEFINITIONS / "locales"], "it")
    for part in ("header", "compare", "nobody", "unavailable", "progress"):
        key = f"{cmd.P}.{part}"
        assert t.t(key, lang="it", done=1, total=2, tracked=1, name="a", mine="b", other="c", theirs="d", value=1, target=2) != key


def test_completing_an_objective_gives_its_reward_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """La ricompensa va al personaggio che completa l'obiettivo, una sola volta, anche se un altro del profilo continua a contare."""
    obj = BY_ID["stalliere"]
    monkeypatch.setitem(BY_ID, "stalliere", type(obj)(obj.id, obj.counter, 1, False, {"gold": 500, "quest_points": 2, "practices": 1}))
    monkeypatch.setitem(svc.BY_COUNTER, "mounts_bought", [BY_ID["stalliere"]])
    a, said = _pg("Uno")
    objectives.add(a, "mounts_bought")
    objectives.add(a, "mounts_bought")
    assert (a.gold, a.quest_points, a.practices) == (500, 2, 1)
    assert sum(s.startswith("objectives.reward") for s in said) == 1
