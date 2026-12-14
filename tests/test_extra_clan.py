"""Estensione `pachimud.extras.clan`: modello, persistenza e regole del clan (`service.py`) su un DB SQLite di prova, enter/startup; e, spenta, niente."""

import asyncio
import sqlite3
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from pachimud.character.models import PlayerCharacter
from pachimud.extras.clan.models import Clan
from pachimud.extras.clan import service
from pachimud.database import migrate
from pachimud.database.base import Base


def run(coro: Any) -> Any:
    return asyncio.run(coro)


@pytest.fixture
def srv() -> Any:
    """Server finto con un DB in memoria, 40 personaggi `p0`..`p39` (un account ciascuno) e nessun giocatore collegato."""
    engine = create_async_engine("sqlite+aiosqlite://")
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def setup() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with factory() as s:
            for i in range(40):
                s.add(PlayerCharacter(name=f"P{i}", account_id=i + 1, race_id="human", class_id="warrior", hit_points_current=10, hit_points_max=10, sex=1,
                                 strength=13, dexterity=13, constitution=13, intelligence=13, wisdom=13, charisma=13, mana_current=1, mana_max=1))
            s.add(PlayerCharacter(name="Twin", account_id=1, race_id="human", class_id="warrior", hit_points_current=10, hit_points_max=10, sex=1,
                                 strength=13, dexterity=13, constitution=13, intelligence=13, wisdom=13, charisma=13, mana_current=1, mana_max=1))
            await s.commit()

    run(setup())

    @asynccontextmanager
    async def get_session():
        async with factory() as session:
            yield session

    return NS(get_session=get_session, i18n=NS(t=lambda k, **a: k))


def test_migration_creates_clan_tables(tmp_path: Path) -> None:
    migrate.init(f"sqlite+aiosqlite:///{tmp_path / 'p.db'}")
    con = sqlite3.connect(tmp_path / "p.db")
    tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    assert {"clan", "clan_member", "clan_diary"} <= tables


def test_found_membership_and_limits(srv: Any) -> None:
    assert run(service.found(srv, "ab", "Alfa", "p0")) is None
    assert run(service.found(srv, "AB", "Beta", "p1")) == "tag_taken"
    assert run(service.found(srv, "cd", "Gamma", "p0")) == "target_in_clan"
    clan = run(service.clan_by_tag(srv, "AB"))
    m, _ = run(service.membership(srv, "P0"))
    assert (m.social_level, m.military_level, m.is_captain) == (1, 1, True)
    assert run(service.add_member(srv, clan, "p1")) is None
    assert run(service.add_member(srv, clan, "p1")) == "target_in_clan"
    assert run(service.add_member(srv, clan, "nobody")) == "no_such_player"
    assert run(service.add_member(srv, clan, "twin")) == "same_account"  # stesso profilo di p0
    for i in range(2, 6):
        assert run(service.add_member(srv, clan, f"p{i}")) is None
    assert run(service.add_member(srv, clan, "p6")) == "too_many_aspirants"  # 5 aspiranti al massimo


def test_levels_respect_circle_commanders_and_captain(srv: Any) -> None:
    run(service.found(srv, "ab", "Alfa", "p0"))
    clan = run(service.clan_by_tag(srv, "ab"))
    for i in range(1, 9):
        run(service.add_member(srv, clan, f"p{i}"))
        run(service.set_level(srv, clan, f"p{i}", 9, "social")) if i > 3 else None
    assert run(service.set_level(srv, clan, "p1", 1, "social")) is None
    assert run(service.set_level(srv, clan, "p2", 1, "social")) is None
    assert run(service.set_level(srv, clan, "p3", 1, "social")) == "too_many_commanders"  # p0, p1, p2
    for who in ("p3", "p4", "p5"):
        assert run(service.set_level(srv, clan, who, 2, "social")) is None
    assert run(service.set_level(srv, clan, "p6", 2, "social")) == "circle_full"  # 6 nel cerchio
    assert run(service.set_level(srv, clan, "p0", 5, "social")) == "captain_level"
    assert run(service.set_level(srv, clan, "p6", 11, "military")) == "bad_level"
    assert run(service.set_level(srv, clan, "nobody", 5, "social")) == "target_not_member"


def test_clan_is_full_at_thirty(srv: Any) -> None:
    run(service.found(srv, "ab", "Alfa", "p0"))
    clan = run(service.clan_by_tag(srv, "ab"))
    for i in range(1, 30):
        assert run(service.add_member(srv, clan, f"p{i}", mercenary=True)) is None  # i mercenari non contano come aspiranti
    assert run(service.add_member(srv, clan, "p30")) == "clan_full"


def test_mercenaries_vanish_at_restart_and_saturday_election(srv: Any) -> None:
    run(service.found(srv, "ab", "Alfa", "p0"))
    clan = run(service.clan_by_tag(srv, "ab"))
    run(service.add_member(srv, clan, "p1"))
    run(service.set_level(srv, clan, "p1", 1, "social"))
    run(service.add_member(srv, clan, "p2", mercenary=True))
    m, _ = run(service.membership(srv, "p2"))
    assert (m.social_level, m.military_level) == (9, 2)
    p0, _ = run(service.membership(srv, "p0"))
    p1, _ = run(service.membership(srv, "p1"))
    assert run(service.set_vote(srv, p0, "p1")) is None and run(service.set_vote(srv, p1, "p1")) is None
    assert run(service.set_vote(srv, p0, "p2")) == "bad_candidate"
    run(service.startup_maintenance(srv, datetime(2026, 11, 25, tzinfo=UTC)))  # mercoledi': solo i mercenari
    assert run(service.membership(srv, "p2")) is None and run(service.membership(srv, "p0"))[0].is_captain
    run(service.startup_maintenance(srv, datetime(2026, 11, 28, tzinfo=UTC)))  # sabato: elezione
    assert run(service.membership(srv, "p1"))[0].is_captain and not run(service.membership(srv, "p0"))[0].is_captain
    assert len(run(service.diary(srv, clan.id))) == 1


def test_glory_never_negative_and_record_kept(srv: Any) -> None:
    run(service.found(srv, "ab", "Alfa", "p0"))
    clan: Clan = run(service.clan_by_tag(srv, "ab"))
    assert run(service.add_glory(srv, clan, 50)) == 50
    assert run(service.add_glory(srv, clan, -80)) == 0
    assert run(service.clan_by_tag(srv, "ab")).glory_record == 50
    from pachimud.character.character import MAX_COUNTER

    assert run(service.add_glory(srv, clan, MAX_COUNTER)) == MAX_COUNTER  # colonna a 32 bit: tetto invece di un salvataggio che fallisce
    assert run(service.add_glory(srv, clan, 10)) == MAX_COUNTER and run(service.clan_by_tag(srv, "ab")).glory_record == MAX_COUNTER


def test_titles_remove_and_disband(srv: Any) -> None:
    run(service.found(srv, "ab", "Alfa", "p0"))
    clan = run(service.clan_by_tag(srv, "ab"))
    run(service.set_title(srv, clan, "social", 2, "Consigliere"))
    assert run(service.clan_by_tag(srv, "ab")).titles == {"social": {"2": "Consigliere"}}
    run(service.add_member(srv, clan, "p1"))
    assert run(service.remove_member(srv, "p1")) is None and run(service.remove_member(srv, "p1")) == "target_not_member"
    assert run(service.disband(srv, "ab")) is None and run(service.all_clans(srv)) == []


def test_enter_and_startup_listeners_are_registered_and_switched_off_nothing_exists() -> None:
    import importlib

    from pachimud import registries
    from pachimud.extras import clan as extension_module
    from pachimud.weather import events

    snap = registries.snapshot()
    try:
        importlib.reload(importlib.import_module("pachimud.extras.clan.commands"))
        importlib.reload(importlib.import_module("pachimud.extras.clan.setup"))
        extension_module.register()
        assert any(f.__module__.endswith("clan.setup") for f in events._listeners["enter"]) and any(f.__module__.endswith("clan.setup") for f in events._listeners["startup"])
        registries.unregister_module("pachimud.extras.clan")
        assert not [f for n in ("enter", "startup") for f in events._listeners[n] if f.__module__.startswith("pachimud.extras.clan.")]  # (altre estensioni accese possono averne)
        asyncio.run(events.emit_async("enter", NS()))  # spenta: nessun errore, nessun lavoro
    finally:
        registries.restore(snap)


def _clan_columns(url: str) -> dict[str, list[tuple[str, bool]]]:
    """Colonne (nome, nullable) delle tabelle del clan in un DB SQLite."""
    con = sqlite3.connect(url.removeprefix("sqlite+aiosqlite:///"))
    return {t: sorted((c[1], not c[3]) for c in con.execute(f"pragma table_info({t})")) for t in ("clan", "clan_member", "clan_diary")}


def test_modelli_spostati_stesso_schema_della_catena_di_migrazioni(tmp_path: Path) -> None:
    """`db init` (dai modelli, ora nell'estensione) e `alembic upgrade head` danno le stesse colonne: nessuna migrazione nuova."""
    from alembic import command

    from pachimud.extras import clan as extension_module

    extension_module.register()
    init_url, chain_url = (f"sqlite+aiosqlite:///{tmp_path / n}.db" for n in ("init", "chain"))
    migrate.init(init_url)
    command.upgrade(migrate.alembic_config(chain_url), "head")
    assert _clan_columns(init_url) == _clan_columns(chain_url) and _clan_columns(init_url)["clan_member"]


def test_db_copy_copia_il_clan_e_rifiuta_tabelle_sconosciute(tmp_path: Path) -> None:
    """Con l'estensione accesa `db copy` copia le tabelle del clan; una sorgente con dati in una tabella che nessun modello conosce (estensione spenta) non si copia in silenzio."""
    from pachimud.database import transfer
    from pachimud.extras import clan as extension_module

    extension_module.register()
    src, dest = (f"sqlite+aiosqlite:///{tmp_path / n}.db" for n in ("src", "dest"))
    migrate.init(src)
    migrate.init(dest)
    con = sqlite3.connect(tmp_path / "src.db")
    con.execute("insert into clan (id, tag, name, glory, glory_record, xp_bank, shout, titles, created_at) values (1, 'x', 'X', 0, 0, 0, '', '{}', '2026-01-01 00:00:00')")
    con.commit()
    assert transfer.copy(src, dest)["clan"] == 1
    con.execute("create table sconosciuta (id integer primary key)")
    con.execute("insert into sconosciuta values (1)")
    con.commit()
    with pytest.raises(RuntimeError, match="sconosciuta"):
        transfer.copy(src, dest, replace=True)


def test_restart_removes_memberships_of_characters_deleted_while_the_extension_was_off(srv: Any) -> None:
    """Spenta l'estensione, la cancellazione di un personaggio non puo' toglierne l'appartenenza (il nucleo non conosce `clan_member`):
    al riavvio con l'estensione accesa le righe senza personaggio spariscono, e un altro account che riusa il nome non le eredita."""
    run(service.found(srv, "ab", "Alfa", "p0"))
    clan = run(service.clan_by_tag(srv, "ab"))
    run(service.add_member(srv, clan, "p1"))

    async def delete_character() -> None:
        from sqlalchemy import delete

        async with srv.get_session() as s:
            await s.execute(delete(PlayerCharacter).where(PlayerCharacter.name == "P1"))
            await s.commit()

    run(delete_character())
    assert run(service.membership(srv, "p1")) is not None
    run(service.startup_maintenance(srv, datetime(2026, 11, 25, tzinfo=UTC)))
    assert run(service.membership(srv, "p1")) is None and run(service.membership(srv, "p0")) is not None


def test_trigger_conditions_clan_and_levels() -> None:
    import importlib

    from pachimud import registries

    snap = registries.snapshot()
    try:
        triggers = importlib.reload(importlib.import_module("pachimud.extras.clan.triggers"))
        member = NS(is_mob=False, clan_id="abc", clan_social=3, clan_military=0)
        loner = NS(is_mob=False, clan_id=None, clan_social=None, clan_military=None)
        zone_mob = NS(is_mob=True, clan_id="2011")
        assert triggers.clan("ABC", None, member) and triggers.clan(["x", "abc"], None, member) and not triggers.clan("none", None, member)
        assert triggers.clan("none", None, loner) and not triggers.clan("abc", None, loner)
        assert triggers.clan(2011, None, zone_mob)  # un mob ha il `clan_id` della zona (un numero nel YAML)
        assert triggers.clanlevel(">= 3", None, member) and not triggers.clanlevel("> 3", None, member) and triggers.clanlevel("0", None, loner)
        assert triggers.milclanlevel("0", None, member) and not triggers.milclanlevel(">= 1", None, member)
        assert not triggers.clanlevel("0", None, zone_mob)  # un mob non ha livelli di clan
    finally:
        registries.restore(snap)
