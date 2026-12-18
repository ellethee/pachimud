"""Stato per personaggio di un'estensione (`ext_<nome>`) sul server vero: login, cambio, salvataggio, nuovo login; e, spenta, il gioco parte."""

import asyncio
import importlib
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pytest
import yaml

from pachimud import hooks, registries
from testdb import arows

from .harness import Client, Game, init_db, start_game, write_zone
from .test_session import relogin


@pytest.fixture
def runes_cfg(tmp_path: Path, make_cfg: Callable[..., Path], db_url: str) -> Path:
    """Config con l'estensione delle rune accesa e il database creato."""
    cfg = make_cfg(database_url=db_url, extra_definition_paths=[str(write_zone(tmp_path / "world"))], start_room=770000, pulse_ms=25, mobs={"alive": False},
                   logging={"level": "WARNING"}, protocols={"mccp": False, "mssp": {"enabled": False}}, extensions=["pachimud.packs.classic", "pachimud.extras.runes"])
    init_db(cfg)
    return cfg


@pytest.fixture
async def runes_game(runes_cfg: Path) -> AsyncIterator[tuple[Game, Path]]:
    """Il server con l'estensione delle rune accesa; a fine test i registri tornano com'erano."""
    snap = registries.snapshot()
    importlib.reload(importlib.import_module("pachimud.extras.runes.commands"))  # gia' importato da un test di prima: i comandi tornano
    cfg = runes_cfg
    game = await start_game(cfg)
    yield game, cfg
    await game.stop()
    registries.restore(snap)


async def _rows(cfg: Path, sql: str) -> list[tuple]:
    """Le righe di `sql` lette direttamente dal database della config."""
    return [tuple(r.values()) for r in await arows(yaml.safe_load(cfg.read_text())["database_url"], sql)]


async def test_extension_state_survives_quit_and_new_login(runes_game: tuple[Game, Path]) -> None:
    game, cfg = runes_game
    assert "runes" in hooks.CHARACTER_STATES
    c = await Client.connect(game.port)
    await c.create_account_and_character("ann", "Ann")
    character = next(iter(game.server.pcs.values())).character
    assert await _rows(cfg, "select count(*) from ext_runes") == [(0,)]  # nessuna riga finche' lo stato resta ai default
    character.ext["runes"].runes = 5
    c.send("quit")
    await c.closed()
    await asyncio.sleep(0.2)
    assert await _rows(cfg, "select runes from ext_runes") == [(5,)]

    await game.stop()
    game2 = await start_game(cfg)
    try:
        c = await relogin(game2, "ann")
        c.send("runes")
        await c.expect("You have 5 runes")
        assert next(iter(game2.server.pcs.values())).character.ext["runes"].runes == 5
        c.close()
    finally:
        await game2.stop()


async def test_only_changed_state_is_written(runes_game: tuple[Game, Path]) -> None:
    """`save_if_dirty` scrive la tabella dell'estensione solo se lo stato e' cambiato, e senza toccare la riga del personaggio."""
    game, cfg = runes_game
    c = await Client.connect(game.port)
    await c.create_account_and_character("bob", "Bob")
    ch = next(iter(game.server.pcs.values())).character
    await ch.save_if_dirty()
    assert not await ch.save_if_dirty()  # niente di nuovo: niente scritture
    ch.ext["runes"].runes = 2
    assert await ch.save_if_dirty() and not ch.dirty
    assert await _rows(cfg, "select runes from ext_runes") == [(2,)]
    assert not await ch.save_if_dirty()
    c.close()


async def test_deleting_the_character_removes_its_state(runes_game: tuple[Game, Path]) -> None:
    game, cfg = runes_game
    c = await Client.connect(game.port)
    await c.create_account_and_character("cat", "Cat")
    ch = next(iter(game.server.pcs.values())).character
    ch.ext["runes"].runes = 1
    await ch.save_if_dirty()
    c.close()
    assert await _rows(cfg, "select count(*) from ext_runes") == [(1,)]
    async with game.server.get_session() as session:
        import sqlalchemy as sa

        await session.execute(sa.text("delete from player_character where id = :i"), {"i": ch.id})
        await session.commit()
    assert await _rows(cfg, "select count(*) from ext_runes") == [(0,)]  # ON DELETE CASCADE
