"""Contatori degli obiettivi di profilo agganciati ai combattimenti, alle abilita' e alle magie (adepto = livello 41+)."""

from fakes import NS
from typing import Any

import pytest

from pachimud import objectives
from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.command import class_skills as cs
from pachimud.fight.combat import set_fighting
from pachimud.mob.mob import Mob
from pachimud.object.enums import ObjectWearPosition
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import WeaponProto
from pachimud.config.loader import load_yaml
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.skill.schema.loader_skill import LoaderSkill


@pytest.fixture
def adds(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    """Registra le chiamate a `objectives.add` come `(contatore, quantita')`."""
    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(objectives, "add", lambda ch, counter, amount=1, **kw: calls.append((counter, amount)))
    return calls


def _pg(world: Any, room: Any, name: str = "Eroe", **kw: Any) -> Character:
    """Un giocatore (con un `player` finto) nella stanza."""
    kw.setdefault("class_levels", {"warrior": 45})
    c = Character(srv=world, name=name, hit_points_current=50, hit_points_max=50, level=45, **kw)
    c.player = NS(t=lambda k, **a: k, send_message=lambda m: None, tell=lambda *m: None)
    c.room = room
    room.characters_present.append(c)
    return c


def _mob(world: Any, room: Any, level: int = 45, **kw: Any) -> Mob:
    """Un mob del livello dato nella stanza."""
    m = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=40, hit_points_max=40, level=level,
            class_levels={"warrior": level}, **kw)
    m.room = room
    return m


def test_adept_kills_by_kind(fake_world: Any, monkeypatch: pytest.MonkeyPatch, adds: list[tuple[str, int]]) -> None:
    """cacciatore_di_draghi, cacciatore_di_nonmorti, cacciatore_di_infernali."""
    from pachimud.fight import combat
    from pachimud.quest import missions, state
    from pachimud.weather import events

    monkeypatch.setattr(combat, "reward", lambda ch, victim: None)
    monkeypatch.setattr(state, "on_kill", lambda ch, victim: None)
    monkeypatch.setattr(missions, "on_kill", lambda ch, victim: None)
    monkeypatch.setattr(events, "emit", lambda *a, **k: None)
    world, room, _ = fake_world
    ch = _pg(world, room)
    for race, expected in (("dragon", [("adept_kills", 1), ("dragon_kills", 1)]), ("zombie", [("adept_kills", 1), ("adept_undead_kills", 1)]),
                           ("devil", [("adept_kills", 1), ("adept_demon_kills", 1)])):
        adds.clear()
        combat._on_mob_killed(ch, _mob(world, room, race_id=race))
        assert adds == expected
    adds.clear()
    combat._on_mob_killed(ch, _mob(world, room, level=10, race_id="zombie"))
    assert adds == []  # un non morto sotto l'adepto non conta


def test_artificiere(make_object: Any, monkeypatch: pytest.MonkeyPatch, adds: list[tuple[str, int]]) -> None:
    from trap_helpers import _as_player, _take_setup, _trap

    from pachimud.object.trap import remove_trap

    c, room, *_ = _take_setup(make_object)
    c = _as_player(c, room, hit_points_current=100, hit_points_max=100)
    c.skill_percentages = {"remove_trap": 100}
    monkeypatch.setattr("pachimud.object.trap.randint", lambda a, b: 50)
    remove_trap(c, _trap(make_object))
    assert adds == [("traps_disarmed", 1)]
    adds.clear()
    c.skill_percentages = {"remove_trap": 1}  # fallisce e la trappola scatta: niente contatore
    remove_trap(c, _trap(make_object, vnum=33))
    assert adds == []


def test_il_furore_di_ugarit(fake_world: Any, monkeypatch: pytest.MonkeyPatch, adds: list[tuple[str, int]]) -> None:
    world, room, _ = fake_world
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    ch = _pg(world, room, skill_percentages={"disarm": 100})
    foe = _mob(world, room)
    foe.equipped[ObjectWearPosition.WIELD] = Object(WeaponProto(vnum=5, keywords="spada", short_description="una spada", long_description="x", object_type="WEAPON"))
    set_fighting(ch, foe)
    monkeypatch.setattr(cs, "randint", lambda a, b: 1)
    cs.disarm_cmd(ch, "orco")
    assert adds == [("adept_disarms", 1)]


def test_manolesta(fake_world: Any, monkeypatch: pytest.MonkeyPatch, adds: list[tuple[str, int]]) -> None:
    from pachimud.command.thief_skills import steal_cmd

    world, room, _ = fake_world
    thief = _pg(world, room, dexterity=10, class_levels={"thief": 45}, skill_percentages={"steal": 100})
    victim = _mob(world, room, gold=5000)
    victim.position = Position.SLEEPING
    monkeypatch.setattr("pachimud.command.thief_skills.randint", lambda a, b: 1)
    steal_cmd(thief, "coins", "orco")
    assert adds == [("adept_coin_thefts", 1)]


def test_sarto(fake_world: Any, monkeypatch: pytest.MonkeyPatch, adds: list[tuple[str, int]]) -> None:
    from pachimud.command import field_skills

    world, room, _ = fake_world
    ch = _pg(world, room)
    world.object_manager = NS(get_new_instance=lambda vnum: (_ for _ in ()).throw(ValueError()))
    corpse: Any = NS(state={"race": "orc", "level": 45}, short_description="un cadavere")  # finto: `_tan` legge solo `state`
    field_skills._tan(ch, corpse, "bag")
    corpse2: Any = NS(state={"race": "orc", "level": 10}, short_description="un cadavere")
    field_skills._tan(ch, corpse2, "bag")
    assert adds == [("adept_skinned", 1)]


def test_nababbo(fake_world: Any, adds: list[tuple[str, int]]) -> None:
    from pachimud.command.actions_objects import _move_taken
    from pachimud.fight.corpse import make_corpse_object, make_money

    world, room, _ = fake_world
    ch = _pg(world, room)
    for pc, expected in ((False, [("mob_corpse_gold", 700)]), (True, [])):
        adds.clear()
        corpse = make_corpse_object("orco", "orco", 5)
        corpse.state["pc"] = pc
        money = make_money(700, "700 monete d'oro")
        corpse.contents.append(money)
        _move_taken(ch, money, corpse, {})
        assert adds == expected


def test_miracolato(fake_world: Any, monkeypatch: pytest.MonkeyPatch, adds: list[tuple[str, int]]) -> None:
    from pachimud.fight.combat import flee
    from pachimud.zone.room.enums import Direction, DoorFlag

    world, room, _ = fake_world
    room.exits = {Direction.NORTH: NS(target_vnum=2, door_flag=DoorFlag.NONE, is_open=True)}
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    ch = _pg(world, room)
    foe = _mob(world, room)
    monkeypatch.setattr(Character, "move_to_room", lambda self, vnum, d=None: None)
    set_fighting(ch, foe)
    ch.hit_points_current = 6  # 12% dei punti: non basta
    assert flee(ch) and adds == []
    set_fighting(ch, foe)
    ch.hit_points_current = 4  # sotto il 10%
    assert flee(ch) and adds == [("adept_desperate_flees", 1)]


def test_soccorritore(fake_world: Any, monkeypatch: pytest.MonkeyPatch, adds: list[tuple[str, int]]) -> None:
    from pachimud.command import fight_skills

    world, room, _ = fake_world
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    ch = _pg(world, room, grouped=True, skill_percentages={"rescue": 100})
    ally = _pg(world, room, "Amico", grouped=True)
    ally.following = ch
    ch.followers.append(ally)
    ally.hit_points_current = 4
    foe = _mob(world, room)
    set_fighting(foe, ally)
    set_fighting(ally, foe)
    monkeypatch.setattr(fight_skills, "randint", lambda a, b: 1)
    fight_skills.rescue_cmd(ch, "Amico")
    assert adds == [("adept_group_rescues", 1)]


def test_impalatore(fake_world: Any, monkeypatch: pytest.MonkeyPatch, adds: list[tuple[str, int]]) -> None:
    from pachimud.command import fight_skills

    world, room, _ = fake_world
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    ch = _pg(world, room, class_levels={"thief": 45}, skill_percentages={"backstab": 100})
    ch.equipped[ObjectWearPosition.WIELD] = Object(WeaponProto(vnum=5, keywords="pugnale", short_description="un pugnale", long_description="x",
                                                               object_type="WEAPON", weapon_type=11))
    foe = _mob(world, room)
    monkeypatch.setattr(fight_skills, "hit", lambda *a, **k: None)
    monkeypatch.setattr(fight_skills, "randint", lambda a, b: 1)
    fight_skills.backstab_cmd(ch, "orco")
    assert adds == [("adept_backstabs", 1)]


def test_scaccia_magico(fake_world: Any, adds: list[tuple[str, int]]) -> None:
    from pachimud.skill.builtin_handlers import _dispel_all

    world, room, _ = fake_world
    sanctuary = LoaderSkill.model_validate(load_yaml(CLASSIC_DEFINITIONS / "skills" / "sanctuary.yaml", dict))
    world.skill_manager = NS(skills={"sanctuary": sanctuary}, affect_skill=lambda n: None)
    ch = _pg(world, room)
    boss = _mob(world, room, level=55, affects={"SANCTUARY": 10})
    _dispel_all(ch, boss, True)
    assert adds == [("sanctuary_dispels", 1)]
    adds.clear()
    weak = _mob(world, room, level=45, affects={"SANCTUARY": 10})  # sotto il livello 51
    _dispel_all(ch, weak, True)
    assert adds == []


def test_cerusico(fake_world: Any, adds: list[tuple[str, int]]) -> None:
    from pachimud.skill.effects import _fx_heal

    world, room, _ = fake_world
    ch = _pg(world, room, grouped=True)
    ally = _pg(world, room, "Amico", grouped=True)
    ally.following = ch
    ch.followers.append(ally)
    ally.hit_points_current = 10
    skill = NS(message=lambda key: None, skill_id="x")
    _fx_heal(skill, {"amount": 30}, ch, ally, 10, lambda *a: False)
    assert adds == []  # non sta combattendo
    ally.fighting = _mob(world, room)
    ally.hit_points_current = 10
    _fx_heal(skill, {"amount": 30}, ch, ally, 10, lambda *a: False)
    assert adds == [("group_healed_in_combat", 30)]


def test_l_unione_fa_la_forza(fake_world: Any, monkeypatch: pytest.MonkeyPatch, adds: list[tuple[str, int]]) -> None:
    from pachimud.character import leveling
    from pachimud.fight.combat import group_gain

    monkeypatch.setattr(leveling, "gain_exp", lambda m, exp: None)
    world, room, _ = fake_world
    a = _pg(world, room, "A", grouped=True)
    b = _pg(world, room, "B", grouped=True)
    b.following = a
    a.followers.append(b)
    group_gain(a, Mob(experience=1000, level=10))
    assert adds == []  # in due non basta
    c = _pg(world, room, "C", grouped=True)
    c.following = a
    a.followers.append(c)
    group_gain(a, Mob(experience=1000, level=10))
    assert [x[0] for x in adds] == ["group_exp"] * 3 and all(x[1] > 0 for x in adds)
