"""Database dei test: SQLite temporaneo di serie, PostgreSQL se c'e' `PACHIMUD_TEST_DATABASE_URL` (test col marker `postgres`).

Le funzioni lavorano con una connessione sincrona di SQLAlchemy (testo SQL, Core, inspector) e valgono per entrambi i database.
"""

import asyncio
import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from alembic import command
from sqlalchemy.engine import Connection

from pachimud.database.database import create_engine
from pachimud.database.migrate import alembic_config

TEST_DATABASE_URL = os.environ.get("PACHIMUD_TEST_DATABASE_URL", "")
"""Database PostgreSQL usa-e-getta (es. `postgresql+asyncpg://luca@localhost/pachimud_ci_prova`): ogni test che lo usa lo svuota."""
SAFE_PREFIX = "pachimud_ci"
"""Il nome del database deve cominciare cosi': i test svuotano lo schema `public` e non devono mai toccare un database vero."""


def url_problem(url: str) -> str | None:
    """Perche' `url` non va bene come database dei test (None se va bene)."""
    parsed = sa.engine.make_url(url)
    if parsed.get_backend_name() != "postgresql":
        return f"PACHIMUD_TEST_DATABASE_URL deve essere un URL PostgreSQL (postgresql+asyncpg://...), non {parsed.drivername}"
    if not (parsed.database or "").startswith(SAFE_PREFIX):
        return f"PACHIMUD_TEST_DATABASE_URL: il nome del database deve cominciare con {SAFE_PREFIX!r} (i test lo svuotano)"
    return None


async def arun_on_db[T](url: str, fn: Callable[[Connection], T]) -> T:
    """Esegue `fn(connessione)` in una transazione su `url` e la conferma (dentro un event loop gia' avviato)."""
    engine = create_engine(url)
    try:
        async with engine.begin() as conn:
            return await conn.run_sync(fn)
    finally:
        await engine.dispose()


def run_on_db[T](url: str, fn: Callable[[Connection], T]) -> T:
    """Come `arun_on_db`, da codice sincrono."""
    return asyncio.run(arun_on_db(url, fn))


def empty_database(sqlite_path: Path) -> str:
    """L'URL di un database vuoto: il file SQLite `sqlite_path` (nuovo), oppure `TEST_DATABASE_URL` con lo schema `public` ricreato."""
    if not TEST_DATABASE_URL:
        return f"sqlite+aiosqlite:///{sqlite_path}"

    def reset(conn: Connection) -> None:
        conn.execute(sa.text("SET LOCAL lock_timeout = '10s'"))  # un server di un test fallito rimasto in transazione: errore, non attesa infinita
        conn.execute(sa.text("DROP SCHEMA public CASCADE"))  # tabelle, tipi enum e sequenze
        conn.execute(sa.text("CREATE SCHEMA public"))

    run_on_db(TEST_DATABASE_URL, reset)
    return TEST_DATABASE_URL


def _neutral(column: sa.Column) -> Any:
    """Un valore valido per una colonna NOT NULL senza default."""
    kind = column.type
    if isinstance(kind, sa.JSON):
        return {}
    if isinstance(kind, sa.DateTime):
        return datetime(2026, 1, 1, tzinfo=UTC if kind.timezone else None)
    if isinstance(kind, sa.Enum):
        return kind.enums[0]
    python_type = kind.python_type
    return False if python_type is bool else 0 if python_type in (int, float) else "x"


def insert_row(conn: Connection, table: str, **values: Any) -> None:
    """Inserisce una riga in `table` (letta dal database, schema di qualunque revisione) riempiendo le colonne NOT NULL senza default
    con un valore neutro del loro tipo; i JSON si passano come oggetti Python."""
    reflected = sa.Table(table, sa.MetaData(), autoload_with=conn)
    row = {c.name: _neutral(c) for c in reflected.columns
           if not c.nullable and c.server_default is None and not (c.primary_key and c.autoincrement)}
    conn.execute(reflected.insert(), [row | values])


def old_character(url: str, revision: str, **values: Any) -> None:
    """Porta il database vuoto `url` alla revisione `revision` e vi scrive l'account 1 con un personaggio (`values`)."""
    command.upgrade(alembic_config(url), revision)

    def seed(conn: Connection) -> None:
        insert_row(conn, "account", id=1, username="vecchio")
        insert_row(conn, "player_character", account_id=1, name="Vecchio", **values)

    run_on_db(url, seed)


def _decoded(value: Any) -> Any:
    """Un JSON letto col testo SQL: SQLite lo da' come stringa, PostgreSQL gia' decodificato."""
    return json.loads(value) if isinstance(value, str) and value[:1] in ("{", "[") else value


def _fetch(sql: str, params: dict[str, Any]) -> Callable[[Connection], list[dict[str, Any]]]:
    return lambda conn: [{k: _decoded(v) for k, v in r._mapping.items()} for r in conn.execute(sa.text(sql), params)]


def rows(url: str, sql: str, **params: Any) -> list[dict[str, Any]]:
    """Le righe di `sql` (parametri `:nome`) come dizionari, con i JSON decodificati su entrambi i database."""
    return run_on_db(url, _fetch(sql, params))


async def arows(url: str, sql: str, **params: Any) -> list[dict[str, Any]]:
    """Come `rows`, dentro un event loop gia' avviato."""
    return await arun_on_db(url, _fetch(sql, params))


def columns(conn: Connection, table: str) -> set[str]:
    """I nomi delle colonne di `table`."""
    return {c["name"] for c in sa.inspect(conn).get_columns(table)}


def schema(conn: Connection) -> dict[str, tuple[list[tuple[str, str, bool]], list[tuple[tuple[str, ...], str, tuple[str, ...]]]]]:
    """Lo schema del database per confrontarne due: per tabella le colonne (nome, tipo principale, nullable) e le chiavi esterne
    (colonne, tabella, colonne riferite). Il tipo principale e' la famiglia di SQLAlchemy (Integer, String, Float, JSON, DateTime,
    enum...: SQLite dichiara FLOAT o DOUBLE per lo stesso numero), col fuso per gli istanti."""
    inspector = sa.inspect(conn)

    def kind(t: Any) -> str:
        return t._type_affinity.__name__ + ("+tz" if getattr(t, "timezone", False) else "")

    return {t: (sorted((c["name"], kind(c["type"]), c["nullable"]) for c in inspector.get_columns(t)),
                sorted((tuple(fk["constrained_columns"]), fk["referred_table"], tuple(fk["referred_columns"]))
                       for fk in inspector.get_foreign_keys(t)))
            for t in inspector.get_table_names()}


def pg_tools_problem(url: str) -> str | None:
    """Perche' `pg_dump`/`pg_restore` non servono il PostgreSQL di `url` (None se vanno): mancano, o sono di una major piu' vecchia del
    server (pg_dump rifiuta un server piu' nuovo). Sincrona: da un test asincrono con `asyncio.to_thread`."""
    if not (shutil.which("pg_dump") and shutil.which("pg_restore")):
        return "pg_dump/pg_restore non installati"
    version = subprocess.run(["pg_dump", "--version"], capture_output=True, text=True, check=True).stdout
    found = re.search(r"\)\s+(\d+)", version)  # "pg_dump (PostgreSQL) 18.6 ..."
    client = int(found.group(1)) if found else 0
    server = int(run_on_db(url, lambda conn: conn.execute(sa.text("show server_version_num")).scalar_one())) // 10000
    return f"pg_dump {client} piu' vecchio del server PostgreSQL {server}" if client < server else None


def pg_restore(url: str, dump: Path) -> None:
    """`pg_restore` del file `dump` nel database PostgreSQL (vuoto) di `url`; la password dell'URL va in `PGPASSWORD`."""
    target = sa.engine.make_url(url)
    options = [f"--{k}={v}" for k, v in (("host", target.host), ("port", target.port), ("username", target.username)) if v]
    env = {**os.environ, **({"PGPASSWORD": target.password} if target.password else {})}
    subprocess.run(["pg_restore", "--no-owner", "--exit-on-error", f"--dbname={target.database}", *options, str(dump)], env=env, check=True)
