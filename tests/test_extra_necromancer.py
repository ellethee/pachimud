"""Estensione `pachimud.extras.necromancer` (manuale 5.2, 11.6): massimo, prelievo, spesa, incantesimi, prompt, GMCP e migrazione; e, spenta, niente."""

import importlib
from collections.abc import Iterator
from types import ModuleType

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from pachimud import registries
from pachimud.character.character import Character
from pachimud.character.prompt import expand
from pachimud.config.loader import load_yaml
from pachimud.database import migrate
from pachimud.extras import necromancer as extension_module
from pachimud.extras.necromancer.souls import gain_souls, souls_max, spend_souls
from pachimud.object.object import make_corpse_object
from pachimud.hooks import VITALS_FIELDS
from pachimud.skill import handlers
from pachimud.skill.schema.loader_skill import LoaderSkill

DEFS = Path(extension_module.__file__).parent / "definitions"


@pytest.fixture(autouse=True)
def spells() -> Iterator[ModuleType]:
    """L'estensione accesa per il test (ritorna il modulo delle magie); a fine test i registri tornano come prima."""
    snap = registries.snapshot()
    module = importlib.reload(importlib.import_module("pachimud.extras.necromancer.spells"))
    extension_module.register()
    yield module
    registries.restore(snap)


def _necro(world: Any, room: Any, level: int = 30) -> Character:
    """Un necromante nella stanza del mondo finto."""
    ch = Character(srv=world, name="Nec", class_levels={"necromancer": level}, level=level, hit_points_current=10, hit_points_max=200)
    ch.room = room
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    return ch


def _skill(name: str) -> LoaderSkill:
    """La skill `name` dell'estensione."""
    return LoaderSkill.model_validate(load_yaml(DEFS / "skills" / f"{name}.yaml", dict))


def test_souls_max_gain_and_spend(fake_world: Any) -> None:
    """Massimo `5 + livello/2` (0 senza la classe), non si supera, spendere senza anime non toglie nulla."""
    world, room, _ = fake_world
    ch = _necro(world, room, 12)
    assert souls_max(ch) == 11 and gain_souls(ch, 20) == 11 and ch.ext["necromancer"].souls == 11
    assert spend_souls(ch, 8) and ch.ext["necromancer"].souls == 3 and not spend_souls(ch, 4) and ch.ext["necromancer"].souls == 3
    ch.class_levels = {"mage": 5}
    assert souls_max(ch) == 0


def test_extract_soul_takes_one_soul_once_per_corpse(fake_world: Any, spells: ModuleType) -> None:
    """`preleva anima`: +1 anima, il cadavere non ne da' una seconda; un cadavere di non morto non ne ha."""
    world, room, _ = fake_world
    ch = _necro(world, room)
    corpse = make_corpse_object("orco", "orco", 5)
    spells.extract_soul(_skill("extract_soul"), ch, corpse, 30)
    spells.extract_soul(_skill("extract_soul"), ch, corpse, 30)
    assert ch.ext["necromancer"].souls == 1 and corpse.state["soul_taken"]
    zombie = make_corpse_object("zombi", "zombi", 5)
    zombie.state["kinds"] = ["undead"]
    spells.extract_soul(_skill("extract_soul"), ch, zombie, 30)
    assert ch.ext["necromancer"].souls == 1


def test_absorb_souls_heals_and_costs_souls(fake_world: Any, spells: ModuleType) -> None:
    """`assorbi anime` costa 2 anime e cura almeno 5 + AN/2; senza anime non cura."""
    world, room, _ = fake_world
    ch = _necro(world, room)
    spells.absorb_souls(_skill("absorb_souls"), ch, ch, 30)
    assert ch.hit_points_current == 10
    ch.ext["necromancer"].souls = 10
    spells.absorb_souls(_skill("absorb_souls"), ch, ch, 30)
    assert ch.ext["necromancer"].souls == 8 and ch.hit_points_current >= 10 + 5 + 5


def test_absorb_souls_major_is_the_same_handler_with_its_own_numbers(fake_world: Any, spells: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """La maggiore non ha codice suo: costo e dadi vengono dal `params:` della magia."""
    world, room, _ = fake_world
    ch = _necro(world, room)
    rolled: list[tuple[int, int]] = []
    monkeypatch.setattr(spells, "roll", lambda count, sides: rolled.append((count, sides)) or 30)
    skill = _skill("absorb_souls_major")
    assert skill.handler == "absorb_souls"
    ch.ext["necromancer"].souls = 10
    spells.absorb_souls(skill, ch, ch, 30)
    assert rolled == [(15, 6)] and ch.ext["necromancer"].souls == 2 and ch.hit_points_current == 10 + 30 + 5


def test_inviolate_rest_needs_six_souls_and_uses_all(fake_world: Any, spells: ModuleType) -> None:
    """`riposo inviolato`: minimo 6 anime, le spende tutte e aggiunge anime/3 ore-mud alla vita del cadavere di un pg."""
    world, room, _ = fake_world
    ch = _necro(world, room)
    corpse = make_corpse_object("pg", "pg", 10)
    corpse.state["pc"] = True
    ch.ext["necromancer"].souls = 5
    spells.inviolate_rest(_skill("inviolate_rest"), ch, corpse, 30)
    assert corpse.state["decay"] == 10 and ch.ext["necromancer"].souls == 5
    ch.ext["necromancer"].souls = 9
    spells.inviolate_rest(_skill("inviolate_rest"), ch, corpse, 30)
    assert corpse.state["decay"] == 13 and ch.ext["necromancer"].souls == 0


def vitals_extra(ch: Any) -> dict[str, Any]:
    """I campi che le estensioni aggiungono a `Char.Vitals`."""
    return {k: v for fn in VITALS_FIELDS.values() for k, v in fn(ch).items()}


def test_souls_in_prompt_gmcp_and_migration(fake_world: Any, tmp_path: Path) -> None:
    """`%z/%Z` nel prompt, `an`/`an_max` in `Char.Vitals` e tabella `ext_necromancer` creata da `db init` (DB di prova)."""
    world, room, _ = fake_world
    ch = _necro(world, room, 12)
    ch.ext["necromancer"].souls = 4
    assert expand(ch, "AN %z/%Z") == "AN 4/11"
    vit = vitals_extra(ch)
    assert vit["an"] == 4 and vit["an_max"] == 11
    migrate.init(f"sqlite+aiosqlite:///{tmp_path / 'd.db'}")
    con = sqlite3.connect(tmp_path / "d.db")
    assert "souls" in {r[1] for r in con.execute("pragma table_info(ext_necromancer)")}
    assert "souls" not in {r[1] for r in con.execute("pragma table_info(player_character)")}
    con.close()


def test_off_there_are_no_handlers_and_the_prompt_ignores_z(fake_world: Any) -> None:
    """Spenta: niente handler delle anime, `%z` resta com'e', `Char.Vitals` senza `an`."""
    registries.unregister_module("pachimud.extras.necromancer")
    assert not {"extract_soul", "extract_soul_major", "absorb_souls", "absorb_souls_major", "black_feast", "inviolate_rest"} & (set(handlers._HANDLERS) | set(handlers._OBJECT_HANDLERS))
    world, room, _ = fake_world
    ch = _necro(world, room, 12)
    assert expand(ch, "AN %z/%Z") == "AN %z/%Z" and "an" not in vitals_extra(ch)
