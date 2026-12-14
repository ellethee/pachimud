"""`scan`/`spot`, `first aid`, `find food/water` e `allspells`."""

import inspect
from types import SimpleNamespace as NS
from typing import Any, cast

from pachimud.character.character import Character
from pachimud.character.regen import tick_affects
from pachimud.command import explore_skills
from pachimud.command.explore_skills import clear_path, find_cmd, first_aid_cmd, scan_cmd
from pachimud.command.skills import spells_cmd
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.mob.mob import Mob
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import FoodProto
from pachimud.skill.schema.loader_skill import LoaderSkill
from pachimud.zone.room.enums import Direction, DoorFlag, SectorType


def pg(world: Any, room: Any, **kw: Any) -> tuple[Character, list[str]]:
    said: list[str] = []
    c = Character(srv=world, name="Ranger", class_levels={"ranger": 10}, level=10, hit_points_current=5, hit_points_max=30,  # type: ignore[arg-type]
                  player=cast(Any, type("Pl", (), {"language": "en", "t": lambda s, k, **a: k, "send_message": said.append, "tell": lambda s, *lines: said.extend(lines)})()), **kw)
    c.room = room
    return c, said


def street(n: int) -> Any:
    return NS(vnum=n, is_void=False, zone_id=1, exits={}, characters_present=[], objects_present=[], echo=lambda *a, **k: None,
              sector_type=SectorType.FIELD, flags=[])


def link(a: Any, b: Any, d: Direction, door: DoorFlag = DoorFlag.NONE, is_open: bool = True) -> None:
    a.exits[d] = NS(target_room=b, target_vnum=b.vnum, door_flag=door, is_open=is_open)
    b.exits[d.opposite] = NS(target_room=a, target_vnum=a.vnum, door_flag=DoorFlag.NONE, is_open=True)


def test_clear_path_vuole_il_ritorno_e_la_porta_aperta() -> None:
    a, b = street(1), street(2)
    link(a, b, Direction.NORTH)
    assert clear_path(a, Direction.NORTH) is b and clear_path(a, Direction.SOUTH) is None
    a.exits[Direction.NORTH].door_flag, a.exits[Direction.NORTH].is_open = DoorFlag.CLOSABLE, False
    assert clear_path(a, Direction.NORTH) is None
    a.exits[Direction.NORTH].is_open = True
    del b.exits[Direction.SOUTH]  # uscita a senso unico: non si vede attraverso
    assert clear_path(a, Direction.NORTH) is None
    link(a, b, Direction.NORTH)
    b.zone_id = 2
    assert clear_path(a, Direction.NORTH) is None


def test_scan_vede_chi_e_vicino_con_la_portata_dei_mortali(fake_world: Any, monkeypatch: Any) -> None:
    world, _, _ = fake_world
    a, b, c, d = street(11), street(12), street(13), street(14)
    world.room = lambda vnum: {r.vnum: r for r in (a, b, c, d)}[vnum]
    link(a, b, Direction.NORTH)
    link(b, c, Direction.NORTH)
    link(c, d, Direction.NORTH)
    monkeypatch.setattr("pachimud.command.explore_skills.randint", lambda low, high: 1)  # con 100% il tiro 1-101 falliva una volta su 101
    ch, said = pg(world, a, skill_percentages={"spot": 100})
    for room, name in ((a, "Qui"), (b, "Uno"), (c, "Due"), (d, "Tre")):
        mob = Mob(srv=world, name=name, keywords=name.lower(), is_mob=True, hit_points_current=5, hit_points_max=5)  # type: ignore[arg-type]
        mob.room = room
    scan_cmd(ch)
    assert said == ["errors.level_required"]  # il comando e' degli immortali: il resto e' il corpo, per chi lo riapre da YAML
    said.clear()
    body = inspect.unwrap(scan_cmd)
    body(ch)
    text = "\n".join(said)
    assert "Qui : skill:spot.range.0" in text and "Uno : skill:spot.range.1 skill:spot.dir.0" in text
    assert "Due : skill:spot.range.2 skill:spot.dir.0" in text and "Tre" not in text  # un mortale arriva a due stanze
    said.clear()
    ch.wait_until = 0
    body(ch, "south")  # a sud non c'e' niente (chi e' qui si vede sempre)
    assert "\n".join(said).count(" : ") == 1 and "Uno" not in "\n".join(said)
    ch.skill_percentages["spot"] = 0
    ch.wait_until = 0
    said.clear()
    body(ch)
    assert said == ["skill:spot.errors.untrained"]


def test_first_aid_cura_e_poi_bisogna_aspettare(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    ch, said = pg(world, room, skill_percentages={"first_aid": 100})
    monkeypatch.setattr(explore_skills, "randint", lambda a, b: 1)
    first_aid_cmd(ch)
    assert ch.hit_points_current > 5 and ch.affects["FIRST_AID"] == 24
    hp = ch.hit_points_current
    first_aid_cmd(ch)
    assert ch.hit_points_current == hp and said[-1] == "skill:first_aid.errors.wait"
    for _ in range(24):
        tick_affects(ch)
    assert "FIRST_AID" not in ch.affects
    ch.skill_percentages["first_aid"] = 10
    monkeypatch.setattr(explore_skills, "randint", lambda a, b: 100)
    first_aid_cmd(ch)
    assert ch.hit_points_current == hp and ch.affects["FIRST_AID"] == 6


def test_find_food_e_water(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    room.sector_type = SectorType.FIELD
    room.flags = []
    ch, said = pg(world, room, skill_percentages={"find_food": 100, "find_water": 100})
    proto = FoodProto(vnum=21, object_type="FOOD", hours=4, keywords="b", short_description="bacche", long_description="l", wear_flags=["TAKE"])
    world.object_manager = NS(get_new_instance=lambda vnum: Object(proto) if vnum == 21 else (_ for _ in ()).throw(ValueError("no")))
    monkeypatch.setattr(explore_skills, "randint", lambda a, b: 1)
    find_cmd(ch, "food")
    assert said[-1] == "skill:find_food.player.found" and [o.short_description for o in ch.inventory] == ["bacche"]
    find_cmd(ch, "water")  # l'oggetto 13 non c'e': il messaggio c'e', l'oggetto no
    assert said[-1] == "skill:find_water.player.found" and len(ch.inventory) == 1
    find_cmd(ch, "boh")
    assert said[-1] == "commands.skills.find.errors.usage"
    monkeypatch.setattr(explore_skills, "randint", lambda a, b: 101)
    find_cmd(ch, "food")
    assert said[-1] == "skill:find_food.player.fail"
    room.sector_type = SectorType.INSIDE
    find_cmd(ch, "food")
    assert said[-1] == "skill:find_food.errors.outside"
    ch.skill_percentages["find_food"] = 0
    find_cmd(ch, "food")
    assert said[-1] == "skill:find_food.errors.untrained"


def test_allspells_elenca_le_magie_con_mana_e_livelli(fake_world: Any, stock_classes: dict) -> None:
    world, room, _ = fake_world
    world.class_manager = NS(classes=stock_classes)
    fireball = LoaderSkill.model_validate(load_yaml(PACKAGED_DEFINITIONS / "skills" / "fireball.yaml", dict))
    world.skill_manager = NS(skills={"fireball": fireball, "kick": LoaderSkill(skill_id="kick", name="kick", kind="skill")})
    ch, said = pg(world, room)
    spells_cmd(ch)
    lines = said[0].split("\n")
    assert lines[0] == "[#  ] %-30s  MANA, Cl, Mu, Dr, So, Pa, Ra, Ps" % "SPELL/SKILL"  # colonne: `spell_column` delle classi
    assert len(lines) == 2 and "fireball" in lines[1] and "<" in lines[1]


def test_look_usa_la_desinenza_del_bersaglio() -> None:
    """`target_sexend` segue il genere di chi si guarda, non di chi guarda."""
    from types import SimpleNamespace

    from pachimud.command.explore import _height_description

    seen: list[dict] = []
    viewer = SimpleNamespace(t=lambda key, **kw: seen.append(kw) or key)
    _height_description(viewer, SimpleNamespace(height=180, gender="female"))  # type: ignore[arg-type]
    assert seen == [{"target_gender": "female"}]


def test_lettere_di_advance_dalle_classi(stock_classes: dict) -> None:
    from pachimud.command.wiz_god import _class_letters

    letters = _class_letters(NS(srv=NS(class_manager=NS(classes=stock_classes))))  # type: ignore[arg-type]
    assert letters == {"m": "mage", "t": "thief", "w": "warrior", "f": "warrior", "c": "cleric", "d": "druid",
                       "k": "monk", "b": "barbarian", "s": "sorcerer", "p": "paladin", "r": "ranger", "i": "psi"}
