"""Magie che creano oggetti, enchant weapon, identify, locate object; quaff, recite e use."""

from types import SimpleNamespace as NS
from typing import Any, Literal

from pachimud.character.character import Character
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import DrinkConProto, ScrollProto, WandProto, WeaponProto
from pachimud.skill import effects
from pachimud.skill.effects import run_object_effects
from pachimud.skill.handlers import run_handler
from pachimud.skill.schema.loader_skill import LoaderSkill

from pachimud.command import magic_items as mi

quaff: Any = mi.quaff_cmd  # i comandi si chiamano con i nomi: il decorator li risolve
recite: Any = mi.recite_cmd
use: Any = mi.use_cmd


def spell(name: str) -> LoaderSkill:
    return LoaderSkill.model_validate(load_yaml(PACKAGED_DEFINITIONS / "skills" / f"{name}.yaml", dict))


def mage(world: Any, room: Any, **kw: Any) -> Character:
    world.skill_manager = NS(skills={n: spell(n) for n in ("cure_light", "create_food", "light", "enchant_weapon", "create_water", "goodberry")},
                             affect_skill=lambda n: None)
    pg = Character(srv=world, name="Mago", class_levels={"mage": 20}, level=20, mana_current=100, mana_max=100,
                   hit_points_current=10, hit_points_max=50, hunger=5, **kw)
    pg.room = room
    return pg


def test_create_food_light_e_goodberry(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room)
    run_handler(spell("create_food"), pg, pg, 10)
    run_handler(spell("light"), pg, pg, 10)
    mushroom, = room.objects_present
    ball, = pg.inventory
    assert mushroom.state["hours"] == 15 and getattr(ball.proto, "hours") == 34 and "GLOW" in ball.extra_flags
    restored = Object.from_json(mushroom.to_json(), lambda v: mushroom)
    assert restored.state["hours"] == 15 and restored.vnum == 11


def test_enchant_weapon_e_create_water(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room)
    pg.alignment = 500
    sword = Object(WeaponProto(vnum=5, keywords="spada", short_description="una spada", long_description="x", object_type="WEAPON"))
    run_object_effects(spell("enchant_weapon"), pg, sword, 25)
    assert sword.affects == {"HITROLL": 2, "DAMROLL": 2} and {"MAGIC", "ANTI_EVIL"} <= set(sword.extra_flags)
    run_object_effects(spell("enchant_weapon"), pg, sword, 25)  # gia' magica: nulla
    assert sword.affects == {"HITROLL": 2, "DAMROLL": 2}
    flask = Object(DrinkConProto(vnum=6, keywords="fiasca", short_description="una fiasca", long_description="x", object_type="DRINKCON", capacity=10, units=0, weight=1))
    run_object_effects(spell("create_water"), pg, flask, 3)
    assert flask.units == 6 and flask.liquid == "water" and flask.weight == 7


def test_quaff_recite_e_use(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room)
    potion = Object(ScrollProto(vnum=7, keywords="pozione", short_description="una pozione", long_description="x", object_type="POTION", level=10, spells=["cure_light"]))
    pg.inventory.append(potion)
    quaff(pg, "pozione")
    assert potion not in pg.inventory and pg.hit_points_current > 10 and pg.hunger == 6
    scroll = Object(ScrollProto(vnum=8, keywords="pergamena", short_description="una pergamena", long_description="x", object_type="SCROLL", level=10, spells=["cure_light"]))
    pg.inventory.append(scroll)
    before = pg.hit_points_current
    recite(pg, "pergamena")
    assert scroll not in pg.inventory and pg.hit_points_current > before
    wand = Object(WandProto(vnum=9, keywords="bacchetta", short_description="una bacchetta", long_description="x", object_type="WAND", level=10, max_charges=2, charges=1, spell="cure_light"))
    pg.equipped[P.HOLD] = wand
    before = pg.hit_points_current
    use(pg, "bacchetta", "Mago")
    assert wand.state["charges"] == 0 and pg.hit_points_current > before
    after = pg.hit_points_current
    use(pg, "bacchetta", "Mago")
    assert pg.hit_points_current == after  # senza forze


def _stick(kind: Literal["WAND", "STAFF"], spell_id: str) -> Object:
    return Object(WandProto(vnum=9, keywords="bastone", short_description="un bastone", long_description="x", object_type=kind, level=20,
                            max_charges=2, charges=2, spell=spell_id))


def test_un_bastone_violento_in_una_stanza_pacifica_consuma_la_carica_ma_non_ferisce(fake_world: Any) -> None:
    """`use`: il bastone non controlla `check_peaceful` (la bacchetta si'): la carica si consuma e
    `damage` non fa nulla nelle stanze `PEACEFUL`."""
    from pachimud.character.enums import Position
    from pachimud.mob.mob import Mob

    world, room, _ = fake_world
    pg = mage(world, room)
    world.skill_manager.skills["magic_missile"] = spell("magic_missile")
    orco = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=100, hit_points_max=100)  # type: ignore[arg-type]
    orco.room = room
    room.characters_present = [pg, orco]
    room.flags = ["peaceful"]
    staff = _stick("STAFF", "magic_missile")
    pg.equipped[P.HOLD] = staff
    use(pg, "bastone")
    assert orco.hit_points_current == 100 and staff.state["charges"] == 1


def test_gli_oggetti_magici_non_aggirano_il_divieto_di_pk(fake_world: Any, monkeypatch: Any) -> None:
    """Come `cast` (`fight.no_pk`): una bacchetta, una pergamena o un bastone con una magia violenta non toccano un giocatore che non
    si puo' combattere."""
    world, room, _ = fake_world
    pg = mage(world, room)
    world.skill_manager.skills["blindness"] = spell("blindness")
    world.nokill = True
    monkeypatch.setattr(effects, "saves_spell", lambda *a: False)
    other = Character(srv=world, name="Beta", class_levels={"mage": 20}, level=20, hit_points_current=50, hit_points_max=50)
    other.room = room
    room.characters_present = [pg, other]
    wand = _stick("WAND", "blindness")
    pg.equipped[P.HOLD] = wand
    use(pg, "bastone", "Beta")
    assert not other.is_affected("BLIND") and wand.state.get("charges", 2) == 2
    pg.equipped[P.HOLD] = staff = _stick("STAFF", "blindness")
    use(pg, "bastone")
    assert not other.is_affected("BLIND") and not pg.is_affected("BLIND")
    scroll = Object(ScrollProto(vnum=8, keywords="pergamena", short_description="una pergamena", long_description="x", object_type="SCROLL",
                                level=20, spells=["blindness"]))
    pg.inventory.append(scroll)
    recite(pg, "pergamena", "Beta")
    assert not other.is_affected("BLIND") and scroll not in pg.inventory  # come nella stanza pacifica, la pergamena brucia


def test_una_bacchetta_o_una_pergamena_ostile_fa_arrabbiare_il_bersaglio(fake_world: Any, monkeypatch: Any) -> None:
    """Come `cast` (lo fanno le magie, es. `blindness`): il mob colpito attacca."""
    from pachimud.character.enums import Position
    from pachimud.mob.mob import Mob

    world, room, _ = fake_world
    pg = mage(world, room)
    world.skill_manager.skills["blindness"] = spell("blindness")
    monkeypatch.setattr(effects, "saves_spell", lambda *a: False)
    orco = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=100, hit_points_max=100)  # type: ignore[arg-type]
    orco.room = room
    room.characters_present = [pg, orco]
    pg.equipped[P.HOLD] = _stick("WAND", "blindness")
    use(pg, "bastone", "orco")
    assert orco.is_affected("BLIND") and orco.fighting is pg and pg.fighting is orco
    orco.affects.clear()
    orco.fighting = pg.fighting = None
    pg.position = Position.STANDING  # `recite` si fa in piedi, non in combattimento
    scroll = Object(ScrollProto(vnum=8, keywords="pergamena", short_description="una pergamena", long_description="x", object_type="SCROLL",
                                level=20, spells=["blindness"]))
    pg.inventory.append(scroll)
    recite(pg, "pergamena", "orco")
    assert orco.is_affected("BLIND") and orco.fighting is pg
