"""Catena alembic completa da un database vuoto, andata e ritorno, e stesso schema di `db init`: su SQLite, o su PostgreSQL con
`PACHIMUD_TEST_DATABASE_URL` (marker `postgres`, vedi `tests/testdb.py`)."""

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from alembic import command

from pachimud.database.migrate import alembic_config
from testdb import run_on_db, schema


def _db(action: str, cfg: Path) -> None:
    """`pachimud db <action>` in un processo a parte: le estensioni della config registrano tabelle e registri globali."""
    result = subprocess.run([sys.executable, "-c", "from pachimud import cli; cli()", "db", action, "--cfg-path", str(cfg)],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr[-3000:]


def test_downgrade_to_base_and_upgrade_again(db_url: str, make_cfg: Callable[..., Path]) -> None:
    """Con le estensioni di `pachimud.yaml.example`: `db upgrade` su un database vuoto, downgrade fino alla base (resta solo
    `alembic_version`) e di nuovo `db upgrade`, con lo stesso schema di prima."""
    cfg = make_cfg(database_url=db_url)
    _db("upgrade", cfg)
    before = run_on_db(db_url, schema)
    alembic = alembic_config(db_url)
    command.downgrade(alembic, "base")
    assert set(run_on_db(db_url, schema)) == {"alembic_version"}
    _db("upgrade", cfg)
    assert run_on_db(db_url, schema) == before


def test_upgrade_gives_the_same_schema_as_init(empty_db: Callable[[], str], make_cfg: Callable[..., Path]) -> None:
    """Con le estensioni di `pachimud.yaml.example`, la catena alembic (`db upgrade`) e i modelli (`db init`) danno lo stesso schema:
    tabelle, colonne, tipi principali, nullable, chiavi esterne."""
    url = empty_db()
    _db("upgrade", make_cfg(database_url=url))
    chain = run_on_db(url, schema)

    url = empty_db()
    _db("init", make_cfg(database_url=url))
    assert run_on_db(url, schema) == chain
