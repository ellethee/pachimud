"""Creazione del database e portabilita' fra SQLite e PostgreSQL (i test con `db_url` girano anche su PostgreSQL con
`PACHIMUD_TEST_DATABASE_URL`, vedi `tests/testdb.py`)."""

import sqlite3
from typing import cast
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

import pachimud.account.models  # noqa: F401
import pachimud.character.models  # noqa: F401
from pachimud.database import migrate
from pachimud.database.base import Base
from testdb import columns, insert_row, old_character, pg_restore, pg_tools_problem, rows, run_on_db


def test_every_table_compiles_for_postgresql() -> None:
    """Senza un server PostgreSQL: lo schema dei modelli si traduce in DDL valido per quel dialetto."""
    dialect = postgresql.dialect()
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=dialect))
        assert "CREATE TABLE" in ddl
        for index in table.indexes:
            str(CreateIndex(index).compile(dialect=dialect))


def test_db_init_creates_tables_stamps_head_and_refuses_twice(db_url: str) -> None:
    url = db_url
    migrate.init(url)
    tables = set(run_on_db(url, lambda conn: sa.inspect(conn).get_table_names()))
    assert {"account", "player_character", "alembic_version"} <= tables
    head = rows(url, "select version_num from alembic_version")[0]["version_num"]
    cols = run_on_db(url, lambda conn: columns(conn, "player_character"))
    assert {"affects", "poison_strength", "speaks", "spellbook"} <= cols and head
    with pytest.raises(RuntimeError, match="upgrade"):
        migrate.init(url)
    migrate.upgrade(url)  # gia' all'ultima versione: nessun errore


def test_database_url_expands_environment_variables(monkeypatch) -> None:
    from pachimud.config.schema.pachimud import PachimudConfig

    monkeypatch.setenv("PG_PASSWORD", "s3cret")
    cfg = PachimudConfig(start_room=1, database_url="postgresql+asyncpg://u:${PG_PASSWORD}@localhost/pachimud")
    assert cfg.database_url == "postgresql+asyncpg://u:s3cret@localhost/pachimud"
    monkeypatch.delenv("PG_PASSWORD")
    with pytest.raises(ValueError, match="PG_PASSWORD"):
        PachimudConfig(start_room=1, database_url="postgresql+asyncpg://u:${PG_PASSWORD}@localhost/pachimud")


def test_asyncpg_url_accepts_libpq_sslmode() -> None:
    from pachimud.config.schema.pachimud import PachimudConfig

    cfg = PachimudConfig(start_room=1, database_url="postgresql+asyncpg://u@/db?host=/var/run/postgresql&sslmode=disable")
    assert cfg.database_url == "postgresql+asyncpg://u@/db?host=/var/run/postgresql&ssl=disable"
    assert "sslmode" in PachimudConfig(start_room=1, database_url="postgresql://u@/db?sslmode=disable").database_url  # altri driver: invariato


def _sample_source(tmp_path: Path) -> str:
    """Un database SQLite aggiornato con un account e un personaggio."""
    from datetime import UTC, datetime

    import sqlalchemy as sa

    from pachimud.account.models import Account
    from pachimud.character.models import PlayerCharacter

    db = tmp_path / "src.db"
    url = f"sqlite+aiosqlite:///{db}"
    migrate.init(url)
    engine = sa.create_engine(f"sqlite:///{db}")
    with engine.begin() as con:
        con.execute(sa.insert(cast(sa.Table, Account.__table__)).values(
            id=7, username="luca", password_hash="hash", created_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), is_banned=False))
        con.execute(sa.insert(cast(sa.Table, PlayerCharacter.__table__)).values(
            id=42, account_id=7, name="Anselmo", level=3, class_levels={"warrior": 3}, race_id="human", class_id="warrior",
            skill_percentages={"sneak": 10}, affects={"SLEEP": 4}, speaks="elvish", position="SLEEPING",
            hit_points_current=20, hit_points_max=20, mana_current=100, mana_max=100, sex=1,
            strength=13, dexterity=13, constitution=13, intelligence=13, wisdom=13, charisma=13))
    engine.dispose()
    return url


def test_copy_moves_accounts_and_characters_keeping_ids(tmp_path: Path, db_url: str) -> None:
    from pachimud.database import transfer

    src = _sample_source(tmp_path)
    dest_url = db_url
    migrate.init(dest_url)
    copied = transfer.copy(src, dest_url)  # le tabelle clan* ed ext_* ci sono solo se le estensioni sono state caricate (in questo processo)
    assert {k: v for k, v in copied.items() if not k.startswith(("clan", "ext_"))} == {"account": 1, "player_character": 1, "board_message": 0, "mail_message": 0, "room_objects": 0}
    assert not any(v for k, v in copied.items() if k.startswith(("clan", "ext_")))
    row = tuple(rows(dest_url,
        "select p.id, p.account_id, p.name, p.class_levels, p.position, p.affects, p.skill_percentages, p.speaks, a.username, a.created_at "
        "from player_character p join account a on a.id = p.account_id"
    )[0].values())
    assert row[:5] == (42, 7, "Anselmo", {"warrior": 3}, "SLEEPING") and row[7:9] == ("elvish", "luca")
    assert "SLEEP" in row[5] and "sneak" in row[6] and str(row[9]).startswith("2026-01-02 03:04:05")
    run_on_db(dest_url, lambda conn: insert_row(conn, "account", username="nuovo", password_hash="h", is_banned=False))
    assert rows(dest_url, "select id from account where username = 'nuovo'") == [{"id": 8}]  # PostgreSQL: la sequenza e' avanzata
    with pytest.raises(RuntimeError, match="--replace"):
        transfer.copy(src, dest_url)  # la destinazione non e' vuota
    assert transfer.copy(src, dest_url, replace=True)["account"] == 1


def test_copy_from_an_older_database_uses_model_defaults(tmp_path: Path, db_url: str) -> None:
    from pachimud.database import transfer

    _sample_source(tmp_path)
    con = sqlite3.connect(tmp_path / "src.db")
    con.execute("alter table player_character drop column speaks")  # come un database di prima di `speaks`
    con.commit()
    migrate.init(db_url)
    transfer.copy(str(tmp_path / "src.db"), db_url)
    assert rows(db_url, "select speaks from player_character") == [{"speaks": "common"}]


def test_copy_needs_the_destination_tables(tmp_path: Path, db_url: str) -> None:
    from pachimud.database import transfer

    src = _sample_source(tmp_path)
    with pytest.raises(RuntimeError, match="db init"):
        transfer.copy(src, db_url)
    with pytest.raises(FileNotFoundError):
        transfer.normalize_source(str(tmp_path / "manca.db"))


def test_normalize_source_traduce_sslmode_per_asyncpg() -> None:
    """Come `database_url`: `sslmode` di libpq diventa `ssl` per asyncpg; gli altri URL restano com'e'."""
    from pachimud.database import transfer

    assert transfer.normalize_source("postgresql+asyncpg://u@/db?host=/s&sslmode=disable") == "postgresql+asyncpg://u@/db?host=/s&ssl=disable"
    assert transfer.normalize_source("sqlite+aiosqlite:///x.db?sslmode=1") == "sqlite+aiosqlite:///x.db?sslmode=1"


def test_bank_migration_sums_old_balance_into_bank_gold(db_url: str) -> None:
    """`bank` (migrazione d1a4b6c8e2f5) confluisce in `bank_gold` e sparisce: nessun saldo va perso."""
    old_character(db_url, "d1a4b6c8e2f5", bank_gold=77, bank=5)
    migrate.upgrade(db_url)
    assert rows(db_url, "select bank_gold from player_character") == [{"bank_gold": 82}]
    assert "bank" not in run_on_db(db_url, lambda conn: columns(conn, "player_character"))


def test_oldest_database_upgrades_to_head_keeping_characters(db_url: str) -> None:
    """Dalla prima revisione alla head: i personaggi restano, le colonne nuove hanno i valori di partenza."""
    old_character(db_url, "64f2026e1334", level=5, class_id="warrior", position="STANDING", bank_gold=77)
    migrate.upgrade(db_url)
    row = rows(db_url, "select * from player_character")[0]
    assert (row["name"], row["level"], row["bank_gold"], row["position"]) == ("Vecchio", 5, 77, "STANDING")
    assert (row["speaks"], row["spellbook"], row["aliases"], row["affect_mods"], row["inventory"]) == ("common", {}, {}, {}, [])
    assert row["current_room_vnum"] is None  # il login lo sposta nella stanza iniziale


def test_db_backup_copies_a_database_that_restores(empty_db, make_cfg, tmp_path: Path) -> None:
    """`pachimud db backup`: un file con data e ora nel nome che si ripristina su un database vuoto e passa `db upgrade` (SQLite: il
    file e' il database; PostgreSQL: `pg_dump -Fc` e `pg_restore`, come in docs/backup.md)."""
    from typer.testing import CliRunner

    from pachimud import app

    url = empty_db()
    migrate.init(url)
    run_on_db(url, lambda conn: insert_row(conn, "account", username="ann", password_hash="x"))
    postgres = url.startswith("postgresql")
    if postgres and (problem := pg_tools_problem(url)):
        pytest.skip(problem)
    result = CliRunner().invoke(app, ["db", "backup", "--cfg-path", str(make_cfg(database_url=url)), "--out-dir", str(tmp_path / "bk")])
    assert result.exit_code == 0, result.output
    dump = Path(result.output.split("Backup: ", 1)[1].strip())
    assert dump.parent == tmp_path / "bk" and dump.suffix == (".dump" if postgres else ".db")
    if postgres:
        restored = empty_db()  # lo stesso database PostgreSQL dei test, svuotato
        pg_restore(restored, dump)
    else:
        restored = f"sqlite+aiosqlite:///{dump}"
    assert rows(restored, "select username from account") == [{"username": "ann"}]
    migrate.upgrade(restored)  # gia' all'ultima versione


def test_db_names_lists_existing_characters_with_a_forbidden_name(db_url: str, make_cfg) -> None:
    """`pachimud db names`: riporta i personaggi creati prima del divieto (`tables/names.yaml`) e non li tocca."""
    from typer.testing import CliRunner

    from pachimud import app

    migrate.init(db_url)

    def seed(conn) -> None:
        insert_row(conn, "account", id=1, username="ann", password_hash="x")
        for name in ("All", "Anselmo", "Qualcuno"):
            insert_row(conn, "player_character", account_id=1, name=name)

    run_on_db(db_url, seed)
    result = CliRunner().invoke(app, ["db", "names", "--cfg-path", str(make_cfg(database_url=db_url))])
    assert result.exit_code == 0, result.output
    assert result.output.splitlines() == ["All", "Qualcuno", "2 personaggi con un nome vietato."]
    assert [r["name"] for r in rows(db_url, "select name from player_character order by name")] == ["All", "Anselmo", "Qualcuno"]


def test_db_promote_raises_every_class_and_refuses_bad_requests(db_url: str, make_cfg) -> None:
    """`pachimud db promote`: tutte le classi al livello (anche `class_levels` vuoto = solo `class_id`), `level` il piu' alto, esperienza
    almeno quella del livello come `advance`; rifiuta personaggi inesistenti, livelli fuori scala o piu' bassi, senza toccare nulla."""
    from typer.testing import CliRunner

    from pachimud import app

    migrate.init(db_url)

    def seed(conn) -> None:
        insert_row(conn, "account", id=1, username="ann", password_hash="x")
        insert_row(conn, "player_character", account_id=1, name="Multi", class_id="mage", level=12, class_levels={"mage": 10, "warrior": 12})
        insert_row(conn, "player_character", account_id=1, name="Solo", class_id="warrior", level=5, class_levels={}, experience=7)

    run_on_db(db_url, seed)
    cfg = str(make_cfg(database_url=db_url))

    def promote(*args: str):
        return CliRunner().invoke(app, ["db", "promote", *args, "--cfg-path", cfg])

    def chars() -> dict[str, tuple]:
        return {r["name"]: (r["level"], r["class_levels"], r["experience"])
                for r in rows(db_url, "select name, level, class_levels, experience from player_character")}

    before = chars()
    for args in (("Nessuno", "60"), ("Multi", "61"), ("Multi", "0"), ("Multi", "11")):
        result = promote(*args)
        assert result.exit_code == 1 and "Errore: ValueError" in result.output, (args, result.output)
    assert chars() == before
    result = promote("multi", "60")
    assert result.exit_code == 0, result.output
    assert "Multi: class_levels: {'mage': 10, 'warrior': 12} -> {'mage': 60, 'warrior': 60}" in result.output
    assert promote("Solo", "60").exit_code == 0
    assert chars() == {"Multi": (60, {"mage": 60, "warrior": 60}, 239000000), "Solo": (60, {"warrior": 60}, 239000000)}
    assert "niente da cambiare" in promote("Solo", "60").output
