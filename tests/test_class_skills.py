"""Abilita' attive di classe (disarm, berserk, feign death, lay on hands, quivering palm)."""

from typing import Any

from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.command import class_skills as cs
from pachimud.config.balance import balance
from pachimud.fight.combat import set_fighting, stop_fighting
from pachimud.mob.mob import Mob
from pachimud.object.enums import ObjectWearPosition
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import WeaponProto


layhands: Any = cs.layhands_cmd  # i comandi si chiamano con i nomi: il decorator li risolve in creature
disarm: Any = cs.disarm_cmd
quivering: Any = cs.quivering_cmd


def _pg(world: Any, room: Any, name: str = "Eroe", **kw: Any) -> Character:
    c = Character(srv=world, name=name, hit_points_current=50, hit_points_max=50, **kw)
    c.room = room
    room.characters_present.append(c)
    return c


def _orc(world: Any, room: Any) -> Mob:
    m = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=40, hit_points_max=40)
    m.room = room
    return m


def test_berserk_toglie_precisione_e_passa_alla_fine_dello_scontro(fake_world: Any, monkeypatch: Any) -> None:
    """`berserk` e' in YAML (`skills/berserk.yaml`, `action:`): costa 15 di mana, mette `BERSERK` e la furia passa con lo scontro."""
    from fakes import NS

    from pachimud.command import declared
    from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
    from pachimud.fight.combat import thac0
    from pachimud.config.loader import load_yaml
    from pachimud.skill import expr
    from pachimud.skill.schema.loader_skill import LoaderSkill

    world, room, _ = fake_world
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    world.skill_manager = NS(skills={"berserk": LoaderSkill.model_validate(load_yaml(CLASSIC_DEFINITIONS / "skills" / "berserk.yaml", dict))})
    ch = _pg(world, room, class_levels={"barbarian": 20}, level=20, mana_current=50, skill_percentages={"berserk": 100})
    foe = _orc(world, room)
    set_fighting(ch, foe)
    calm = thac0(ch)
    monkeypatch.setitem(expr._FUNCTIONS, "number", lambda a, b: a)  # il tiro riesce sempre
    declared._skill("berserk", {"skill": "berserk"})(ch)
    assert ch.is_affected("BERSERK") and ch.mana_current == 35 and thac0(ch) == calm + 3
    stop_fighting(ch)
    assert not ch.is_affected("BERSERK")


def test_lay_on_hands_cura_una_volta_al_giorno(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    ch = _pg(world, room, class_levels={"paladin": 10}, level=10, alignment=500, skill_percentages={"lay_on_hands": 100})
    friend = _pg(world, room, "Amico", alignment=500)
    friend.hit_points_current = 10
    monkeypatch.setattr(cs, "randint", lambda a, b: 1)
    layhands(ch, "Amico")
    assert friend.hit_points_current == 30  # livello 10 * 2 (allineamento >= 350)
    ch.wait_until = 0.0
    layhands(ch, "Amico")
    assert friend.hit_points_current == 30 and "lay_on_hands" in ch.affects


def test_feign_death_ferma_lo_scontro(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    ch = _pg(world, room, class_levels={"monk": 10}, level=10, skill_percentages={"feign_death": 100})
    foe = _orc(world, room)
    set_fighting(ch, foe)
    set_fighting(foe, ch)
    monkeypatch.setattr(cs, "randint", lambda a, b: 1)
    cs.feign_cmd(ch)
    assert ch.fighting is None and foe.fighting is None and ch.position == Position.SLEEPING


def test_disarm_fa_cadere_l_arma_e_il_palmo_vibrante_ha_la_sua_attesa(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    ch = _pg(world, room, class_levels={"warrior": 10}, level=10, skill_percentages={"disarm": 100})
    foe = _orc(world, room)
    sword = Object(WeaponProto(vnum=5, keywords="spada", short_description="una spada", long_description="x", object_type="WEAPON"))
    foe.equipped[ObjectWearPosition.WIELD] = sword
    set_fighting(ch, foe)
    monkeypatch.setattr(cs, "randint", lambda a, b: 1)
    disarm(ch, "orco")
    assert ObjectWearPosition.WIELD not in foe.equipped and sword in room.objects_present
    monk = _pg(world, room, "Monaco", class_levels={"monk": 40}, level=40, skill_percentages={"quivering_palm": 100})
    monk.hit_points_max = 500
    cs.apply_affect(monk, "quivering_palm", balance.skills.once_a_week, {})
    other = _orc(world, room)
    set_fighting(monk, other)
    quivering(monk, "orco")
    assert other.hit_points_current == 40  # nessun colpo: la settimana non e' passata


def test_i_numeri_letti_dai_comandi_stanno_nei_params_delle_abilita() -> None:
    """Ogni `skill_param(ch, "<abilita'>", "<voce>")` dei comandi ha la sua voce nel `params:` del YAML della abilita'."""
    import re
    from pathlib import Path

    from fakes import stock_skills

    skills = stock_skills()
    source = Path(cs.__file__).read_text(encoding="utf-8")
    used = set(re.findall(r'skill_param\(ch, "(\w+)", "(\w+)"\)', source))
    assert used and all(key in skills[skill].params for skill, key in used), sorted(used)
