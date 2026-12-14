"""`pachimud db backup`: una copia del database con data e ora nel nome (`docs/backup.md`).

PostgreSQL: `pg_dump --format=custom` (il programma del sistema, stessa major del server o piu' nuova), da ripristinare con
`pg_restore`. SQLite: copia coerente del file con l'API di backup di SQLite (anche a server acceso, a differenza di `cp`)."""

import os
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime
from pathlib import Path

import sqlalchemy as sa


def backup(database_url: str, out_dir: Path, now: datetime | None = None) -> Path:
    """Copia il database di `database_url` in `out_dir` (`<nome>-AAAAMMGG-HHMMSS.dump` o `.db`) e ritorna il file. Se la copia
    fallisce non resta un file a meta'. La password dell'URL passa a `pg_dump` in `PGPASSWORD`, mai negli argomenti."""
    url = sa.engine.make_url(database_url)
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    backend = url.get_backend_name()
    if backend == "sqlite":
        source = Path(url.database or "")
        if not source.is_file():
            raise FileNotFoundError(f"database SQLite {source} inesistente")
        target = out_dir / f"{source.stem}-{stamp}.db"
        try:
            with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(target)) as dst:
                src.backup(dst)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return target
    if backend != "postgresql":
        raise ValueError(f"backup non previsto per {backend}")
    target = out_dir / f"{url.database}-{stamp}.dump"
    command = ["pg_dump", "--format=custom", f"--file={target}", f"--dbname={url.database}"]
    command += [f"--{name}={value}" for name, value in (("host", url.host), ("port", url.port), ("username", url.username)) if value]
    env = {**os.environ, **({"PGPASSWORD": url.password} if url.password else {})}
    try:
        subprocess.run(command, env=env, check=True)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return target
