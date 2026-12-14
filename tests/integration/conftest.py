"""Fixture dei test end-to-end: config con zona di prova, database dei test (SQLite, o PostgreSQL con `PACHIMUD_TEST_DATABASE_URL`) e server avviato."""

from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pytest

from .harness import START_ROOM, Game, init_db, start_game, write_zone


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Marca `integration` ogni test di questa cartella."""
    for item in items:
        if "tests/integration/" in item.nodeid:
            item.add_marker(pytest.mark.integration)


@pytest.fixture
def itest_cfg(tmp_path: Path, make_cfg: Callable[..., Path], db_url: str) -> Path:
    """Config di prova con la zona minima, `start_room` al suo interno, mob fermi, pulse veloci e 127.0.0.1 esente dai limiti."""
    cfg = make_cfg(database_url=db_url, extra_definition_paths=[str(write_zone(tmp_path / "world"))], start_room=START_ROOM, pulse_ms=25,
                   mobs={"alive": False}, logging={"level": "WARNING"}, protocols={"mccp": False, "mssp": {"enabled": False}})
    init_db(cfg)
    return cfg


@pytest.fixture
async def game(itest_cfg: Path) -> AsyncIterator[Game]:
    """Il server in ascolto."""
    g = await start_game(itest_cfg)
    yield g
    await g.stop()
