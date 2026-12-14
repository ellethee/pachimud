"""Abilita' passive: dodge, switch opponents, avoid back attack, retreat; classi di sneak, hide e pick lock."""

from types import SimpleNamespace as NS
from typing import Any

from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.command import fight as fight_cmd
from pachimud.command import fight_skills
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.fight import combat
from pachimud.fight.combat import damage, dodge_reduce, flee
from pachimud.mob.mob import Mob
from pachimud.skill.schema.loader_skill import LoaderSkill
from pachimud.zone.room.enums import Direction, DoorFlag


def mob(world: Any, room: Any, name: str = "orco") -> Mob:
    m = Mob(srv=world, name=name, keywords=name, is_mob=True, hit_points_current=100, hit_points_max=100)  # type: ignore[arg-type]
    m.room = room
    return m


def player(world: Any, room: Any, classes: dict[str, int], **skills: int) -> Character:
    pg = Character(srv=world, name="Eroe", class_levels=classes, level=max(classes.values()), skill_percentages=dict(skills),  # type: ignore[arg-type]
                   hit_points_current=100, hit_points_max=100)
    pg.room = room
    return pg


def test_dodge_riduce_il_danno_di_un_punto_o_tre(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    victim, attacker = player(world, room, {"paladin": 10}, dodge=100), mob(world, room)
    monkeypatch.setattr(combat, "randint", lambda a, b: a)  # il tiro riesce e toglie il minimo
    assert dodge_reduce(attacker, victim, 10) == 9
    victim.skill_percentages["dodge"] = 0
    assert dodge_reduce(attacker, victim, 10) == 10  # senza abilita': nulla


def test_il_monaco_puo_schivare_del_tutto(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    victim, attacker = player(world, room, {"monk": 30}, dodge=100), mob(world, room)
    monkeypatch.setattr(combat, "randint", lambda a, b: a)  # 1 < 100 * 30: schiva
    assert dodge_reduce(attacker, victim, 10) == 0
    monkeypatch.setattr(combat, "randint", lambda a, b: 1 if b == 101 else 20000 if b == 20000 else a)  # non schiva del tutto
    attacker2 = player(world, room, {"monk": 30})
    assert dodge_reduce(attacker2, victim, 10) == 10 - 1 - 3  # 1 per il dodge, 30 // 10 dal livello di chi attacca


def test_switch_opponents(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    ch, a, b = player(world, room, {"paladin": 10}, switch_opponents=100), mob(world, room, "a"), mob(world, room, "b")
    world.mobs, world.pcs, world.linkdead = {1: a, 2: b}, {}, {}
    damage(a, ch, 0)  # `ch` e `a` combattono
    monkeypatch.setattr(fight_cmd, "randint", lambda x, y: 1)
    ch.position = Position.FIGHTING
    fight_cmd._switch_opponents(ch, b)
    assert ch.fighting is b
    ch.skill_percentages["switch_opponents"] = 0
    fight_cmd._switch_opponents(ch, a)
    assert ch.fighting is b  # senza abilita': "fai del tuo meglio"


def test_avoid_back_attack_inizia_lo_scontro(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    thief = player(world, room, {"thief": 10})
    victim = player(world, room, {"barbarian": 10}, avoid_back_attack=100)
    victim.name = "Barb"
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    monkeypatch.setattr(fight_skills, "randint", lambda a, b: 1)
    victim.position = Position.STANDING
    assert fight_skills._avoids_back_attack(thief, victim)
    assert thief.fighting is victim and victim.fighting is thief
    victim.position = Position.SITTING
    assert not fight_skills._avoids_back_attack(thief, victim)  # seduto: non se ne accorge


def test_retreat_riuscita_non_costa_esperienza(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.character import leveling

    world, room, other = fake_world
    room.exits = {Direction.SOUTH: NS(target_vnum=2, door_flag=DoorFlag.NONE, is_open=True),
                  Direction.NORTH: NS(target_vnum=2, door_flag=DoorFlag.NONE, is_open=True)}
    ch, foe = player(world, room, {"warrior": 20}, retreat=100), mob(world, room)
    world.mobs, world.pcs, world.linkdead = {1: foe}, {}, {}
    lost: list[int] = []
    monkeypatch.setattr(leveling, "gain_exp", lambda c, n: lost.append(n))
    monkeypatch.setattr(Character, "move_to_room", lambda self, vnum, d=None: lost.append(vnum if d else -1) or None)
    ch.position = Position.FIGHTING
    damage(foe, ch, 0)
    monkeypatch.setattr(combat, "randint", lambda a, b: 1)
    assert flee(ch) and lost == [2]  # prima uscita (nord), nessuna perdita
    ch.position = Position.FIGHTING
    damage(foe, ch, 0)
    ch.skill_percentages["retreat"] = 0
    monkeypatch.setattr(combat, "randint", lambda a, b: 100)
    assert flee(ch) and len(lost) == 3 and lost[-1] < 0  # nel panico: perde esperienza


def test_classi_e_livelli_delle_abilita_passive() -> None:
    def levels(name: str) -> dict[str, int]:
        return LoaderSkill.model_validate(load_yaml(PACKAGED_DEFINITIONS / "skills" / f"{name}.yaml", dict)).levels

    # livelli minimi per classe
    assert levels("sneak") == {"thief": 7, "monk": 7, "ranger": 7}
    assert levels("hide") == {"thief": 7, "monk": 7, "barbarian": 10, "ranger": 7}
    assert levels("pick_lock") == {"thief": 1, "monk": 15}
    assert set(levels("dodge")) == {"paladin", "ranger", "monk", "barbarian"} and levels("avoid_back_attack") == {"barbarian": 1}
    assert levels("cure_serious")["paladin"] == 31 and levels("energy_drain")["mage"] == 32 and levels("animate_dead")["cleric"] == 21


def test_conoscenze_assegnate_alle_classi() -> None:
    """Incantesimi e abilita' di conoscenza assegnati alle classi."""
    def levels(name: str) -> dict[str, int]:
        return LoaderSkill.model_validate(load_yaml(PACKAGED_DEFINITIONS / "skills" / f"{name}.yaml", dict)).levels

    assert levels("heal")["druid"] == 34 and levels("geyser")["druid"] == 15 and levels("familiar")["druid"] == 2
    assert {"cleric": 28, "druid": 31, "paladin": 41}.items() <= levels("remove_silence").items()
    assert levels("immune_poison") == {"druid": 25, "mage": 48, "sorcerer": 48, "ranger": 50}
    assert {"barbarian": 9, "warrior": 9, "paladin": 9, "ranger": 9}.items() <= levels("doorbash").items()
    assert levels("dual_wield") == {"ranger": 1}


def test_consider_valuta_il_mob_e_con_le_abilita_di_tipo_da_i_dettagli(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.command import consider

    run: Any = consider.consider_cmd  # il comando riceve il nome: l'injection lo risolve

    world, room, _ = fake_world
    ch = player(world, room, {"warrior": 10})
    foe = mob(world, room, "lupo")
    foe.race_id, foe.level = "wolf", 30
    world.mobs, world.pcs, world.linkdead = {1: foe}, {}, {}
    said: list[str] = []
    ch.message = said.append  # type: ignore[method-assign]
    ch.tell = lambda *lines: said.extend(lines)  # type: ignore[method-assign]
    run(ch, "lupo")
    assert said[-1].startswith("commands.explore.consider.level.") and len(said) == 1  # nessuna abilita': solo il giudizio
    said.clear()
    ch.skill_percentages["consider_animal"] = 100
    monkeypatch.setattr(consider, "randint", lambda a, b: 1)
    run(ch, "lupo")
    assert "commands.explore.consider.kind.animal" in said and any(m.startswith("commands.explore.consider.damroll") for m in said)


def test_lore_da_un_bonus_al_backstab(fake_world: Any) -> None:
    world, room, _ = fake_world
    thief, foe = player(world, room, {"thief": 20}, consider_animal=80), mob(world, room, "lupo")
    foe.race_id = "wolf"
    assert fight_skills._lore_bonus(thief, foe) == 2
    thief.skill_percentages["consider_animal"] = 50
    assert fight_skills._lore_bonus(thief, foe) == 1
    foe.race_id = "human"
    assert fight_skills._lore_bonus(thief, foe) == 0
