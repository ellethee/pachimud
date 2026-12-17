"""Persistenza delle cavalcature personali: migrazione `e6b2c8d4f1a9` e andata e ritorno di un personaggio (DB di prova SQLite; la migrazione anche su PostgreSQL con PACHIMUD_TEST_DATABASE_URL)."""

import asyncio
from pathlib import Path

from alembic import command
from sqlalchemy import select

from pachimud.account.models import Account
from pachimud.character.models import PlayerCharacter
from pachimud.database import migrate
from pachimud.database.database import create_engine, create_session_factory
from testdb import columns, old_character, rows, run_on_db

MOUNTS = {"owned": [{"mob": 61, "name": "Fulmine", "color": "black", "dead": False, "hp": 12, "mv": 30, "parked": 1.5}], "active": None}


def test_personal_mounts_roundtrip_in_the_database(tmp_path: Path) -> None:
    url = f"sqlite+aiosqlite:///{tmp_path / 'm.db'}"
    migrate.init(url)

    async def roundtrip() -> dict:
        engine = create_engine(url)
        try:
            factory = create_session_factory(engine)
            async with factory() as session:
                acc = Account(username="a", password_hash="x")
                session.add(acc)
                await session.flush()
                session.add(PlayerCharacter(account_id=acc.id, name="Bo", hit_points_current=1, hit_points_max=1, sex=1, class_id="warrior",
                                            race_id="human", strength=10, dexterity=10, constitution=10, intelligence=10, wisdom=10,
                                            charisma=10, mana_current=1, mana_max=1, personal_mounts=MOUNTS))
                await session.commit()
            async with factory() as session:
                return (await session.execute(select(PlayerCharacter))).scalar_one().personal_mounts
        finally:
            await engine.dispose()

    assert asyncio.run(roundtrip()) == MOUNTS


def test_migration_adds_an_empty_column_and_downgrades(db_url: str) -> None:
    old_character(db_url, "d4e7a1c9b358", class_id="warrior", position="STANDING")
    migrate.upgrade(db_url)
    assert rows(db_url, "select personal_mounts from player_character") == [{"personal_mounts": {}}]
    command.downgrade(migrate.alembic_config(db_url), "d4e7a1c9b358")
    assert "personal_mounts" not in run_on_db(db_url, lambda conn: columns(conn, "player_character"))
