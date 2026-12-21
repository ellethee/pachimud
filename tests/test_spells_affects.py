"""Cecita', invisibilita', paralisi, volo, maledizione: effetti e uso nel motore (vista, posizione, movimento)."""

from fakes import NS
from typing import Any

from pachimud.character.character import Character
from pachimud.character.light import can_see_obj
from pachimud.character.regen import tick_affects
from pachimud.config.loader import load_yaml
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.fight.combat import thac0, update_pos, armor_class
from pachimud.mob.mob import Mob
from pachimud.skill import effects
from pachimud.skill.effects import apply_affect, run_effects, run_object_effects
from pachimud.skill.schema.loader_skill import LoaderSkill
from pachimud.zone.room.room import can_see


def spell(name: str) -> LoaderSkill:
    return LoaderSkill.model_validate(load_yaml(CLASSIC_DEFINITIONS / "skills" / f"{name}.yaml", dict))


def two(world: Any, room: Any) -> tuple[Character, Character]:
    a = Character(srv=world, name="Alfa", class_levels={"mage": 20}, level=20, hit_points_current=50, hit_points_max=50)
    b = Character(srv=world, name="Beta", class_levels={"mage": 5}, level=5, hit_points_current=50, hit_points_max=50)
    a.room = b.room = room
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    world.skill_manager = NS(skills={}, affect_skill=lambda n: None)
    return a, b


def test_blindness_acceca_e_torna_con_cure_blind(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    monkeypatch.setattr(effects, "saves_spell", lambda *x: False)
    ca, th = armor_class(b), thac0(b)
    run_effects(spell("blindness"), a, b, 20)
    assert b.affects["BLIND"] == 10 and armor_class(b) == ca + 20 and thac0(b) == th + 4
    assert not can_see(b, a) and can_see(a, b)  # il cieco non vede nessuno
    run_effects(spell("cure_blind"), a, b, 20)
    assert "BLIND" not in b.affects and can_see(b, a) and armor_class(b) == ca


def test_invisibile_si_vede_solo_con_detect_o_vista_vera(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    run_effects(spell("invisible"), a, a, 20)
    assert a.affects["INVISIBLE"] == 24 and not can_see(b, a)
    apply_affect(b, "DETECT_INVIS", 5, {})
    assert can_see(b, a)
    b.affects.clear()
    apply_affect(b, "TRUE_SIGHT", 5, {})
    assert can_see(b, a)


def test_oggetto_invisibile_e_cieco(fake_world: Any) -> None:
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import GenericProto

    world, room, _ = fake_world
    a, b = two(world, room)
    obj = Object(GenericProto(vnum=5, object_type="TRASH", keywords="x", short_description="x", long_description="x"))
    run_object_effects(spell("invisible"), a, obj, 20)
    assert "INVISIBLE" in obj.extra_flags and not can_see_obj(b, obj)
    apply_affect(b, "DETECT_INVIS", 5, {})
    assert can_see_obj(b, obj)
    b.affects.clear()
    obj.state.clear()
    apply_affect(b, "BLIND", 5, {})
    assert not can_see_obj(b, obj)


def test_paralisi_stordisce_e_resta_finche_dura(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.character.enums import Position

    world, room, _ = fake_world
    a, b = two(world, room)
    monkeypatch.setattr(effects, "saves_spell", lambda *x: False)
    run_effects(spell("paralysis"), a, b, 20)
    assert b.position == Position.STUNNED and b.affects["PARALYSIS"] == 24
    update_pos(b)
    assert b.position == Position.STUNNED  # punti ferita positivi, ma paralizzato
    run_effects(spell("remove_paralysis"), a, b, 20)
    assert "PARALYSIS" not in b.affects and b.position == Position.STANDING
    run_effects(spell("paralysis"), a, b, 1)
    for _ in range(5):
        tick_affects(b)
    assert b.position == Position.STANDING  # scaduta: si rialza


def test_maledizione_su_creatura_e_su_oggetto_e_remove_curse(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import WeaponProto
    from pachimud.skill.casting import cast_level  # noqa: F401

    world, room, _ = fake_world
    a, b = two(world, room)
    monkeypatch.setattr(effects, "saves_spell", lambda *x: False)
    run_effects(spell("curse"), a, b, 20)
    assert b.affects["CURSE"] == 168 and b.affect_mods["CURSE"] == {"hitroll": -1, "saving_para": 1}
    run_effects(spell("remove_curse"), a, b, 20)
    assert "CURSE" not in b.affects
    sword = Object(WeaponProto(vnum=6, object_type="WEAPON", keywords="s", short_description="s", long_description="s", dice_count=1, die_size=6))
    run_object_effects(spell("curse"), a, sword, 20)
    assert sword.no_drop and "ANTI_GOOD" in sword.extra_flags and sword.weapon_dice == (1, 5)
    b.equipped[1] = sword  # type: ignore[index]
    run_effects(spell("remove_curse"), a, b, 20)  # niente maledizione sulla creatura: libera l'oggetto che porta
    assert not sword.no_drop


def test_volo_e_terreno(fake_world: Any) -> None:
    from pachimud.command.movement import terrain_error
    from pachimud.zone.room.enums import SectorType

    world, room, _ = fake_world
    a, _b = two(world, room)
    room.sector_type = SectorType.CITY
    sky = NS(sector_type=SectorType.FLYING)
    water = NS(sector_type=SectorType.WATER_NOSWIM)
    deep = NS(sector_type=SectorType.UNDERWATER)
    assert terrain_error(a, sky) == "need_fly" and terrain_error(a, water) == "need_boat" and terrain_error(a, deep) == "need_gills"
    run_effects(spell("fly"), a, a, 20)
    assert terrain_error(a, sky) is None and terrain_error(a, water) is None and terrain_error(a, deep) == "need_gills"
    run_effects(spell("water_breath"), a, a, 20)
    assert terrain_error(a, deep) is None


def test_fear_e_scare_fanno_fuggire(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.skill import builtin_handlers

    world, room, _ = fake_world
    a, b = two(world, room)
    fled: list[Any] = []
    monkeypatch.setattr(builtin_handlers, "flee", lambda who: fled.append(who) or True)
    monkeypatch.setattr(builtin_handlers, "saves_spell", lambda *x: False)
    run_effects(spell("fear"), a, b, 20)
    assert fled == [b]
    run_effects(spell("scare"), a, b, 20)  # livello 5: ancora spaventabile
    assert fled == [b, b]
    b.set_class_level("mage", 6)
    run_effects(spell("scare"), a, b, 20)
    assert fled == [b, b]


def test_pword_blind_e_fly_group(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    b.hit_points_max = 100
    run_effects(spell("pword_blind"), a, b, 20)
    assert b.is_affected("BLIND")
    c = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=500, hit_points_max=500)
    c.room = room
    run_effects(spell("pword_blind"), a, c, 20)
    assert not c.is_affected("BLIND")
    run_effects(spell("fly_group"), a, a, 20)
    assert a.affects["FLYING"] == 23


def test_i_numeri_delle_magie_stanno_nei_params_del_yaml(fake_world: Any, monkeypatch: Any) -> None:
    """Soglie, margini e durate di `scare`, `pword_blind` e `slow_poison` non sono nel codice: cambiando il `params:` cambia la magia."""
    from pachimud.skill import builtin_handlers

    world, room, _ = fake_world
    a, b = two(world, room)
    fled: list[Any] = []
    monkeypatch.setattr(builtin_handlers, "flee", lambda who: fled.append(who) or True)
    scare = spell("scare")
    b.set_class_level("mage", 6)
    run_effects(scare, a, b, 20)
    assert fled == []
    scare.params["max_level"] = 6
    run_effects(scare, a, b, 20)
    assert fled == [b]
    b.hit_points_max = 100
    blind = spell("pword_blind")
    blind.params["max_hp"] = 99
    run_effects(blind, a, b, 20)
    assert not b.is_affected("BLIND")


def test_ogni_magia_con_numeri_li_dichiara_nei_params() -> None:
    """Le chiavi che gli handler leggono con `LoaderSkill.param` esistono nei YAML di serie: senza, la magia solleverebbe `KeyError`."""
    from fakes import stock_skills

    attese = {"harm": {"max_damage"}, "pword_kill": {"hp_base", "kill_factor"}, "earthquake": {"hole_level", "kill_factor"}, "slow_poison": {"duration"},
              "fear": {"level_margin"}, "scare": {"max_level"}, "pword_blind": {"max_hp"}, "protection_from_evil_group": {"duration"},
              "energy_drain": {"alignment_loss", "kill_damage"}, "animal_friendship": {"cooldown", "duration"},
              "charm_person": {"level_margin", "arcane_save"}, "charm_monster": {"level_margin", "arcane_save"}, "charm_veggie": {"level_margin", "arcane_save"},
              "conjure_elemental": {"duration"}, "golem": {"extra_attack_level"}, "light": {"base_hours"}, "dispel_magic": {"strip_level"},
              "green_slime": {"min_damage", "max_damage", "hp_divisor"}}
    skills = stock_skills()
    for sid, keys in attese.items():
        assert keys <= set(skills[sid].params), sid
    assert skills["charm_veggie"].param("level_margin") > skills["charm_person"].param("level_margin")
