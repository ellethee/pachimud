"""Creazione e aggiornamento del database dal comando `pachimud db` (senza `alembic.ini`)."""

import asyncio
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from pachimud.database.base import Base
from pachimud.database.database import create_engine
from pachimud.database.registry import extension_tables, load_models

MIGRATIONS_DIR = Path(__file__).parent.parent / "migrations"
"""Le migrazioni viaggiano col pacchetto."""


def alembic_config(database_url: str) -> Config:
    """La configurazione di alembic per `database_url`, con le migrazioni del pacchetto."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def upgrade(database_url: str) -> None:
    """Porta il database all'ultima versione (`alembic upgrade head`)."""
    command.upgrade(alembic_config(database_url), "head")
    asyncio.run(_create_extension_tables(database_url))


async def _create_extension_tables(database_url: str) -> None:
    """Crea le tabelle `ext_*` e quelle dei `model_module` delle estensioni caricate che mancano (es. i clan, se l'estensione e' stata accesa su un DB nato senza)."""
    engine = create_engine(database_url)
    try:
        async with engine.begin() as conn:
            tables = [t for t in Base.metadata.sorted_tables if t.name.startswith("ext_") or t.name in extension_tables()]
            await conn.run_sync(lambda c: Base.metadata.create_all(c, tables=tables, checkfirst=True))
    finally:
        await engine.dispose()


async def _has_tables(database_url: str) -> bool:
    engine = create_engine(database_url)
    try:
        async with engine.connect() as conn:
            return bool(await conn.run_sync(lambda c: sa.inspect(c).get_table_names()))
    finally:
        await engine.dispose()


async def _create_all(database_url: str) -> None:
    engine = create_engine(database_url)
    try:
        async with engine.begin() as conn:
            load_models()

            await conn.run_sync(Base.metadata.create_all)
    finally:
        await engine.dispose()


def init(database_url: str) -> None:
    """Crea le tabelle in un database vuoto dai modelli e lo segna all'ultima versione. Il percorso giusto per un
    database nuovo (PostgreSQL compreso): la catena di migrazioni parte da schemi vecchi e vale per chi li ha gia'.
    Solleva `RuntimeError` se il database ha gia' delle tabelle."""
    if asyncio.run(_has_tables(database_url)):
        raise RuntimeError("Il database ha gia' delle tabelle: usa `pachimud db upgrade`.")
    asyncio.run(_create_all(database_url))
    command.stamp(alembic_config(database_url), "head")
