from contextlib import asynccontextmanager
from typing import AsyncGenerator

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine


def _configure_sqlite(engine: AsyncEngine) -> None:
    """Register a `connect` hook that tunes SQLite for a multi-player server.

    - `busy_timeout`: set *first*, before anything that might need to wait
      for a lock — including the `journal_mode=WAL` switch just below,
      which itself grabs a brief exclusive lock to change mode. Without a
      busy_timeout already in place, that switch has zero grace period and
      raises `sqlite3.OperationalError: database is locked` on the
      slightest contention (e.g. a leftover hot rollback-journal from a
      previous connection needing recovery, or a second connection opening
      at the same moment). 30 s: the wait runs in aiosqlite's thread, so
      the game loop keeps going (F12.4 measured 5 s failing under load).
    - `journal_mode=WAL`: without it, any two connections touching the
      database around the same time (e.g. two players logging in at once)
      can raise "database is locked" the moment either one commits. WAL
      lets readers and the one writer proceed without blocking each other
      on every commit.
    - `foreign_keys=ON`: SQLite disables FK enforcement per connection
      unless told otherwise.
    """
    if not engine.sync_engine.dialect.name == "sqlite":
        return

    @sa.event.listens_for(engine.sync_engine, "connect")  # type: ignore[attr-defined]
    def _set_sqlite_pragma(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA busy_timeout=30000")  # 30 s come `save_timeout`: con 5 s, 20 account creati insieme su una macchina carica fallivano
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_engine(database_url: str, *, echo: bool = False, command_timeout: float = 0) -> AsyncEngine:
    """Create a configured async engine for `database_url`. `command_timeout` (secondi, 0 = nessuno) e' il tetto di ogni query
    con asyncpg (PostgreSQL); SQLite ha gia' `busy_timeout`."""
    connect_args = {"command_timeout": command_timeout} if command_timeout and "asyncpg" in database_url.split(":", 1)[0] else {}
    engine = create_async_engine(database_url, echo=echo, connect_args=connect_args)
    _configure_sqlite(engine)
    return engine


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Build a session factory bound to `engine`."""
    return async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def get_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncSession, None]:
    """Yield a session from `session_factory`, as an async context manager.

    This is the standard per-unit-of-work entry point for callers above
    the repository layer (e.g. the game server, one call per command):

        async with get_session(state.session_factory) as session:
            repo = SomeRepository(session)
            ...
            await session.commit()

    Repositories never commit (see `repositories/base.py`), so the
    caller using this context manager is responsible for committing
    before it exits.
    """
    async with session_factory() as session:
        yield session
