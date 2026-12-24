"""Una partita vera col solo pacchetto `pachimud.packs.base`: un'elfa maga lancia una magia di base e uccide il topo."""

import asyncio
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pytest

from .harness import START_ROOM, Client, Game, init_db, start_game, write_zone


@pytest.fixture
def base_cfg(tmp_path: Path, make_cfg: Callable[..., Path], db_url: str) -> Path:
    """Config con `extensions: [pachimud.packs.base]` (niente classic, niente estensioni opzionali) e la zona minima."""
    cfg = make_cfg(database_url=db_url, extensions=["pachimud.packs.base"], extra_definition_paths=[str(write_zone(tmp_path / "world"))],
                   start_room=START_ROOM, pulse_ms=25, mobs={"alive": False}, logging={"level": "WARNING"},
                   protocols={"mccp": False, "mssp": {"enabled": False}})
    init_db(cfg)
    return cfg


@pytest.fixture
async def base_game(base_cfg: Path) -> AsyncIterator[Game]:
    """Il server in ascolto con la sola base."""
    game = await start_game(base_cfg)
    yield game
    await game.stop()


async def test_elfa_maga_con_la_sola_base(base_game: Game) -> None:
    c = await Client.connect(base_game.port)
    await c.say("Account name: ", "tester")
    await c.say("(y/n): ", "y")
    await c.say("Choose a password: ", "secret1")
    await c.say("again: ", "secret1")
    await c.say("Choice (< to go back): ", "en")
    await c.say("Character name: ", "Elwen")
    await c.say("(y/n): ", "y")
    await c.say("Choose your race:", "elf")
    await c.say("Choice (? for help", "elf")
    await c.say("Choose your sex:", "female")
    await c.say("Choice (< to go back): ", "female")
    await c.say("Choose your class:", "mage")
    await c.say("Choice (? for help", "mage")
    await c.enter_game()
    character = next(iter(base_game.server.pcs.values())).character
    assert character.race_id == "elf" and set(character.class_levels) == {"mage"}
    assert {"magic_missile", "shield", "armor"} <= set(base_game.server.skill_manager.skills)
    assert "fireball" in base_game.server.skill_manager.skills and "berserk" not in base_game.server.skill_manager.skills
    character.skill_percentages["magic_missile"] = 100  # un livello 1 non l'ha ancora esercitata
    c.send("north")
    await c.expect("Seconda stanza")
    c.send("cast 'magic missile' topo")
    await c.expect("un topo dies.", timeout=20)
    await asyncio.sleep(0.2)
    assert character.experience > 0
