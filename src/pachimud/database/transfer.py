"""Copia dei dati da un database a un altro (es. da SQLite a PostgreSQL), tabella per tabella."""

import asyncio
import re
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection

from pachimud.database.base import Base
from pachimud.database.database import create_engine
from pachimud.database.registry import load_models

load_models()  # registra le tabelle del nucleo su `Base.metadata`; quelle delle estensioni le registra il loro `register()`


def normalize_source(source: str) -> str:
    """Un percorso di file SQLite diventa l'URL `sqlite+aiosqlite:///<percorso assoluto>`; un URL resta com'e'
    (con `sslmode` tradotto in `ssl` per asyncpg, come in `database_url`)."""
    if "://" in source:
        return re.sub(r"([?&])sslmode=", r"\1ssl=", source) if "+asyncpg" in source else source
    path = Path(source).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"{path}: il file del database non esiste")
    return f"sqlite+aiosqlite:///{path}"


def _tables() -> list[sa.Table]:
    """Le tabelle dei dati, genitori prima dei figli (`alembic_version` non e' un modello e non si copia)."""
    return list(Base.metadata.sorted_tables)


async def _columns(conn: AsyncConnection, table: sa.Table) -> set[str] | None:
    """Colonne che `table` ha nel database di `conn`; `None` se la tabella non c'e'."""
    names = await conn.run_sync(lambda c: sa.inspect(c).get_table_names())
    if table.name not in names:
        return None
    return {col["name"] for col in await conn.run_sync(lambda c: sa.inspect(c).get_columns(table.name))}


async def _reset_sequences(conn: AsyncConnection) -> None:
    """In PostgreSQL gli `id` copiati non avanzano la sequenza: la porta al massimo, o il prossimo inserimento collide."""
    if conn.dialect.name != "postgresql":
        return
    for table in _tables():
        if "id" in table.c and table.c.id.primary_key and isinstance(table.c.id.type, sa.Integer):
            await conn.execute(
                sa.text(
                    f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                    f"COALESCE((SELECT MAX(id) FROM {table.name}), 1), (SELECT COUNT(*) FROM {table.name}) > 0)"
                )
            )


async def copy_database(source_url: str, dest_url: str, *, replace: bool = False) -> dict[str, int]:
    """Copia account e personaggi (e ogni altra tabella dei modelli) da `source_url` a `dest_url`, conservando gli `id`.

    Le colonne che mancano nella sorgente (database di una versione piu' vecchia) prendono il valore predefinito del
    modello; quelle che la sorgente ha in piu' si ignorano. La destinazione deve avere le tabelle (`pachimud db init`) ed
    essere vuota, a meno di `replace` che la svuota prima. Tutto in una transazione: se qualcosa fallisce non cambia
    nulla. Ritorna le righe copiate per tabella."""
    source, dest = create_engine(source_url), create_engine(dest_url)
    copied: dict[str, int] = {}
    try:
        async with source.connect() as src, dest.begin() as dst:
            tables = _tables()
            for table in tables:
                if await _columns(dst, table) is None:
                    raise RuntimeError(f"La destinazione non ha la tabella {table.name}: esegui prima `pachimud db init`.")
            known = {t.name for t in tables} | {"alembic_version"}
            for name in await src.run_sync(lambda c: sa.inspect(c).get_table_names()):
                if name not in known and (await src.execute(sa.text(f'SELECT 1 FROM "{name}" LIMIT 1'))).first():
                    raise RuntimeError(f"La sorgente ha dati nella tabella {name} che nessun modello caricato conosce: accendi l'estensione che la definisce (`extensions` di pachimud.yaml) e riprova.")
            for table in reversed(tables):  # i figli prima dei genitori
                has_rows = (await dst.execute(sa.select(sa.func.count()).select_from(table))).scalar_one()
                if has_rows and not replace:
                    raise RuntimeError(f"La destinazione ha gia' dati in {table.name}: usa --replace per svuotarla.")
                if has_rows:
                    await dst.execute(sa.delete(table))
            for table in tables:
                present = await _columns(src, table)
                if present is None:
                    copied[table.name] = 0
                    continue
                common = [table.c[name] for name in table.c.keys() if name in present]
                rows = [dict(row._mapping) for row in (await src.execute(sa.select(*common).order_by(*table.primary_key.columns))).all()]
                if rows:
                    await dst.execute(sa.insert(table), rows)
                copied[table.name] = len(rows)
            await _reset_sequences(dst)
    finally:
        await source.dispose()
        await dest.dispose()
    return copied


def copy(source: str, dest_url: str, *, replace: bool = False) -> dict[str, int]:
    """Versione sincrona di `copy_database` per il comando `pachimud db copy`."""
    return asyncio.run(copy_database(normalize_source(source), dest_url, replace=replace))
