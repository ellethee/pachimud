"""teleport, word of recall, summon e le evocazioni di mob."""

from types import SimpleNamespace as NS
from typing import Any

from pachimud.character.ability_tables import AbilityTables
from pachimud.character.character import Character
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.mob.mob import Mob
from pachimud.skill.effects import run_effects
from pachimud.skill.handlers import run_handler
from pachimud.skill.schema.loader_skill import LoaderSkill


def spell(name: str) -> LoaderSkill:
    return LoaderSkill.model_validate(load_yaml(PACKAGED_DEFINITIONS / "skills" / f"{name}.yaml", dict))


def _setup(fake_world: Any) -> tuple[Any, Any, Any, Character]:
    world, here, there = fake_world
    for r in (here, there):
        r.flags, r.name, r.sector_type = [], f"stanza {r.vnum}", 2
    world.rooms = {1: here, 2: there}
    world.cfg = NS(start_room=2)
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    pg = Character(srv=world, name="Mago", class_levels={"mage": 30}, level=30, charisma=11, hit_points_current=10, hit_points_max=10)
    pg.room = here
    return world, here, there, pg


def test_word_of_recall_e_teleport(fake_world: Any, monkeypatch: Any) -> None:
    world, here, there, pg = _setup(fake_world)
    run_handler(spell("word_of_recall"), pg, pg, 20)
    assert pg.room is there


def test_word_of_recall_bloccato_e_teleport(fake_world: Any, monkeypatch: Any) -> None:
    world, here, there, pg = _setup(fake_world)
    here.flags = ["NO_SUMMON"]
    run_handler(spell("word_of_recall"), pg, pg, 20)
    assert pg.room is here  # bloccato
    here.flags = []
    monkeypatch.setattr("random.choice", lambda rooms: there)
    run_handler(spell("teleport"), pg, pg, 20)
    assert pg.room is there


def test_summon_porta_qui_chi_e_lontano(fake_world: Any) -> None:
    world, here, there, pg = _setup(fake_world)
    friend = Character(srv=world, name="Amico", level=5, hit_points_current=10, hit_points_max=10)
    friend.room = there
    run_handler(spell("summon"), pg, friend, 30)
    assert friend.room is here


def test_evocazione_di_mob_con_cooldown(fake_world: Any) -> None:
    world, here, there, pg = _setup(fake_world)
    made: list[Mob] = []

    def new(vnum: int) -> Mob:
        m = Mob(srv=world, name="lupo", keywords="lupo", is_mob=True, hit_points_current=5, hit_points_max=5, vnum=vnum, instance_id=len(made) + 1, flags=["aggressive"])
        made.append(m)
        return m

    world.mob_manager = NS(get_new_instance=new)
    world.ability_tables = AbilityTables(chr_followers=[5])  # senza tabelle nessuno puo' avere seguaci
    run_effects(spell("animal_summon_1"), pg, pg, 20)
    assert len(made) == 4 and all(m.following is pg and m.is_affected("CHARM") for m in made)
    assert 9007 <= made[0].vnum <= 9011 and "aggressive" not in made[0].flags and "sentinel" in made[0].flags
    run_effects(spell("animal_summon_1"), pg, pg, 20)  # una volta ogni 48 ore
    assert len(made) == 4 and "ANIMAL_SUM" in pg.affects


def test_word_of_recall_porta_alla_citta_del_personaggio(fake_world: Any) -> None:
    world, here, there, pg = _setup(fake_world)
    world.cfg = NS(start_room=1)
    world.room = lambda vnum: world.rooms.get(vnum)
    pg.hometown = 2
    pg.room = here
    run_handler(spell("word_of_recall"), pg, pg, 20)
    assert pg.room is there
