"""Abilita' attive di classe: disarm, doorbash, feign death, bellow, quivering palm e le abilita' dei
paladini (heroic rescue, blessing, lay on hands, holy warcry). `berserk` e `springleap` sono in YAML (`action:` di `skills/berserk.yaml` e
`skills/spring_leap.yaml`, eseguite da `skill/actions.py`; `docs/abilita-yaml.md`).

shortcut: la memoria dei mob (odio e paura) non c'e'."""

from __future__ import annotations

from random import randint

from pachimud.character.classes.abilities import ability_level, has_ability
from pachimud.character.creature import Creature, has_skills
from pachimud.character.enums import Position
from pachimud.character.equipment import unequip
from pachimud.character.race.kinds import is_kind
from pachimud.character.saving import is_immortal, max_level, saves_spell
from pachimud.config.balance import balance
from pachimud.character.soundproof import apply_soundproof
from pachimud.fight.combat import (
    attackers, check_peaceful, damage, flee, hit_or_miss, learn_cap, learn_from_mistake, set_fighting, set_wait, stop_fighting, tables,
    update_pos, violence_pulses,
)
from pachimud.object.enums import ObjectWearPosition
from pachimud.skill.effects import apply_affect, run_effects
from pachimud.skill.followers import circle_follow
from pachimud.zone.room.enums import Direction
from pachimud.zone.room.room import Exit

from pachimud.common.helpers.target import get_carried_target, get_character_target, get_object_target
from pachimud.object.trap import remove_trap

from .actions_doors_containers import find_door_target
from .args import MaybeCritter
from .fight_skills import _can, _learned, skill_param
from .registry import command
from pachimud import objectives

GROUP = "fight"
GROUP_DESCRIPTION = "Combattimento"



def _same_group(a: Creature, b: Creature) -> bool:
    """Stesso capogruppo e tutti e due in gruppo."""
    return (a.following or a) is (b.following or b) and a.grouped and b.grouped


def _class_level(ch: Creature, ability: str) -> int:
    """Il livello nella classe che ha la capacita' (il livello da paladino per `blessing`, `layhands`, `warcry`); un immortale il suo."""
    return ability_level(ch, ability) if not is_immortal(ch) else max_level(ch)


def _cast_free(ch: Creature, skill_id: str, target: Creature, level: int) -> None:
    """Una magia senza mana ne' concentrazione (lanciata direttamente dall'abilita')."""
    manager = ch.srv.skill_manager
    if (skill := manager.skills.get(skill_id)) is not None:
        run_effects(skill, ch, target, level)


@command("disarm")
def disarm_cmd(character: Creature, *words: str) -> None:
    """Fa volare via l'arma dell'avversario (guerrieri, monaci, barbari, ranger e paladini); `disarm <oggetto>` senza avversario
    disinnesca una trappola (ladri, con l'abilita' `remove_trap`)."""
    ch = character
    if check_peaceful(ch):
        return
    victim = get_character_target(ch, words[0]) if words else None
    if victim is None:
        victim = ch.fighting
    if victim is None:
        _disarm_trap(ch, words[0] if words else "")
    elif victim is ch:
        ch.message(ch.t("skill:disarm.errors.self"))
    elif victim is not ch.fighting:
        ch.message(ch.t("skill:disarm.errors.not_fighting"))
    elif attackers(ch) > 3:
        ch.message(ch.t("fight.skill.no_space"))
    elif _can(ch, "disarm"):
        _disarm(ch, victim)


def _disarm_trap(ch: Creature, name: str) -> None:
    """Il ramo `disarm <trappola>`: serve `remove_trap`; la trappola e' nella stanza o tra le cose che porti."""
    if not _learned(ch, "remove_trap"):
        ch.message(ch.t("skill:disarm.errors.who"))
    elif ch.mounted_on is not None:
        ch.message(ch.t("skill:remove_trap.errors.mounted"))
    elif (trap := get_object_target(ch, name) or get_carried_target(ch, name)) is None:
        ch.message(ch.t("skill:remove_trap.errors.what"))
    else:
        remove_trap(ch, trap)


def _disarm(ch: Creature, victim: Creature) -> None:
    percent = randint(1, 101)
    if ch.dexterity:
        percent -= tables(ch).miss_att(ch.dexterity) * 10
    if victim.dexterity:
        percent += tables(victim).reaction(victim.dexterity) * 10
    if ObjectWearPosition.WIELD not in ch.equipped and not has_ability(ch, "martial_arts"):  # il monaco disarma a mani nude
        percent += 50
    percent += max_level(victim) * (2 if has_ability(victim, "martial_arts") else 1)
    percent -= max_level(ch) if has_ability(ch, "martial_arts") else max_level(ch) >> 1
    pulses = violence_pulses(ch)
    if percent > _learned(ch, "disarm"):
        ch.qrm(to_me="skill:disarm.player.fail", to_room="skill:disarm.room.fail", params={"target": victim.name})
        ch.position = Position.SITTING
        learn_from_mistake(ch, "disarm")
        set_wait(ch, pulses * 3)
        return
    weapon = unequip(victim, ObjectWearPosition.WIELD) if ObjectWearPosition.WIELD in victim.equipped else None
    if weapon is not None:
        victim.room.objects_present.append(weapon)
        if victim.is_mob and max_level(victim) >= balance.levels.adept:  # IL FURORE DI UGARIT: mob di livello minimo adepto

            objectives.add(ch, "adept_disarms")
        ch.qrm(to_me="skill:disarm.player.done", to_target=(victim, "skill:disarm.target.done"), to_room="skill:disarm.room.done",
               params={"object": weapon.short_description, "target": victim.name})
    else:
        ch.qrm(to_me="skill:disarm.player.noweapon", to_room="skill:disarm.room.noweapon", params={"target": victim.name})
    if victim.is_mob and victim.position > Position.SLEEPING and victim.fighting is None:
        set_fighting(victim, ch)
    set_wait(victim, pulses * 2)
    set_wait(ch, pulses * 2)


def _slam(ch: Creature, door: Exit) -> None:
    """La porta non cede, ci si fa male e si resta storditi."""
    name = door.door_name or ""
    secret = getattr(door, "is_secret", False) or name.lower() == "secret"
    label = ch.t("skill:doorbash.door.wall") if secret else name or ch.t("skill:doorbash.door.barrier")
    ch.tell(ch.t("skill:doorbash.player.wall", door=label), ch.t("skill:doorbash.player.ouch"))
    ch.room.echo("skill:doorbash.room.wall", exclude=[ch], actor=ch, player=ch.name, door=label)
    ch.hit_points_current = max(0, ch.hit_points_current - randint(1, skill_param(ch, "doorbash", "hurt_dice")) * skill_param(ch, "doorbash", "hurt_multiplier"))
    ch.position = Position.STUNNED


@command("doorbash")
def doorbash_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Sfonda una porta a spallate (barbari)."""
    ch = character
    if not _can(ch, "doorbash"):
        return
    if ch.move_max and ch.move_current < skill_param(ch, "doorbash", "move_cost"):
        ch.message(ch.t("skill:doorbash.errors.tired"))
        return
    if ch.mounted_on:
        ch.message(ch.t("skill:doorbash.errors.mounted"))
        return
    door = find_door_target(ch, f"commands.{GROUP}.doorbash", word, direction)
    if not isinstance(door, Exit):
        if door is None and word:
            ch.room.echo("skill:doorbash.room.bewildered", exclude=[ch], actor=ch, player=ch.name)
        return
    if door.direction == Direction.UP:
        ch.message(ch.t("skill:doorbash.errors.up"))
        return
    where = ch.t(f"directions.{door.direction.name.lower()}")
    ch.message(ch.t("skill:doorbash.player.charge", direction=where))
    ch.room.echo("skill:doorbash.room.charge", exclude=[ch], actor=ch, player=ch.name, direction=where)
    pulses = violence_pulses(ch)
    if ch.move_max:
        ch.move_current -= skill_param(ch, "doorbash", "move_cost")
    if not door.is_closed and door.target_vnum:  # niente da sfondare: si carica nella stanza accanto
        ch.move_to_room(door.target_vnum, door.direction.name.lower())
        set_wait(ch, pulses * 3)
        return
    if door.is_locked and "PICKPROOF" in door.door_flag.name:
        _slam(ch, door)
        return
    if randint(1, 100) > _learned(ch, "doorbash"):
        _slam(ch, door)
        learn_from_mistake(ch, "doorbash")
        return
    label = door.door_name or ch.t("skill:doorbash.door.barrier")
    ch.message(ch.t("skill:doorbash.player.burst", door=label))
    ch.room.echo("skill:doorbash.room.burst", exclude=[ch], actor=ch, player=ch.name, door=label)
    door.is_locked, door.is_open = False, True
    if back := door.back:
        back.is_locked, back.is_open = False, True
    ch.hit_points_current = max(1, ch.hit_points_current - randint(1, 5))
    if randint(1, 20) > ch.dexterity and door.target_vnum:  # non basta la Destrezza per non volare nella stanza accanto
        ch.move_to_room(door.target_vnum, door.direction.name.lower())
        set_wait(ch, pulses * 3)
    else:
        set_wait(ch, pulses)


@command("feign")
def feign_cmd(character: Creature, *_: str) -> None:
    """Finge la tua morte per sfuggire a un combattimento (monaci)."""
    ch = character
    if not ch.fighting:
        ch.message(ch.t("skill:feign_death.errors.not_fighting"))
    elif not _can(ch, "feign"):
        return
    elif ch.mounted_on:
        ch.message(ch.t("skill:feign_death.errors.mounted"))
    else:
        learned, pulses = _learned(ch, "feign_death"), violence_pulses(ch)
        ch.message(ch.t("skill:feign_death.player.try"))
        ch.room.echo("skill:feign_death.room.dead", exclude=[ch], actor=ch, player=ch.name)
        if randint(1, 101) < learned:
            stop_fighting(ch)
            for t in [c for c in ch.room.characters_present if c.fighting is ch]:
                stop_fighting(t)
                if randint(1, 101) < learned // 2:
                    ch.hidden = True
                ch.position = Position.SLEEPING
            set_wait(ch, pulses * 2)
        else:
            ch.position = Position.SLEEPING
            set_wait(ch, pulses * 3)
            if has_skills(ch) and 0 < learned < learn_cap(ch) and randint(1, 101) > learned:
                ch.skill_percentages["feign_death"] = learned + 1


@command("bellow")
def bellow_cmd(character: Creature, *_: str) -> None:
    """Un ruggito che stordisce o spaventa chi e' qui (guerrieri e barbari)."""
    ch = character
    if not _can(ch, "bellow") or check_peaceful(ch) or apply_soundproof(ch):
        return
    if ch.mana_current < skill_param(ch, "bellow", "mana"):
        ch.message(ch.t("skill:bellow.errors.mana"))
        return
    pulses = violence_pulses(ch)
    if randint(1, 101) >= _learned(ch, "bellow"):
        ch.qrm(to_me="skill:bellow.player.fail", to_room="skill:bellow.room.fail")
        learn_from_mistake(ch, "bellow")
        set_wait(ch, pulses * 3)
        return
    ch.mana_current -= skill_param(ch, "bellow", "mana")
    ch.qrm(to_me="skill:bellow.player.done", to_room="skill:bellow.room.done")
    for victim in [c for c in ch.room.characters_present if c is not ch and not is_immortal(c) and not _same_group(ch, c)]:
        if max_level(victim) - skill_param(ch, "bellow", "level_margin") > max_level(ch):  # piu' forte di lui: nulla, ma si arrabbia
            set_fighting(victim, ch)
        elif saves_spell(victim, "para"):
            set_fighting(victim, ch)
        elif max_level(ch) + randint(1, skill_param(ch, "bellow", "stun_dice")) > skill_param(ch, "bellow", "stun_over"):
            ch.qrm(to_me="skill:bellow.player.stun", to_room="skill:bellow.room.stun", params={"target": victim.name})
            victim.position = Position.STUNNED
        else:
            ch.qrm(to_me="skill:bellow.player.scare", to_room="skill:bellow.room.scare", params={"target": victim.name})
            flee(victim)
    set_wait(ch, pulses * 3)


@command("quivering")
def quivering_cmd(character: Creature, target: MaybeCritter = None, *_: str) -> None:
    """Il palmo vibrante: puo' uccidere un umanoide (monaci, una volta alla settimana)."""
    ch = character
    if check_peaceful(ch) or not _can(ch, "quivering"):
        return
    victim = target or ch.fighting
    if victim is None:
        ch.message(ch.t("skill:quivering_palm.errors.who"))
    elif attackers(ch) > 3 or attackers(victim) >= 3:
        ch.message(ch.t("skill:quivering_palm.errors.close"))
    elif not is_kind(victim, "people"):
        ch.message(ch.t("skill:quivering_palm.errors.humanoid"))
    else:
        ch.message(ch.t("skill:quivering_palm.player.start"))
        if "quivering_palm" in ch.affects:
            ch.message(ch.t("skill:quivering_palm.errors.once"))
        elif randint(1, 101) > _learned(ch, "quivering_palm"):
            ch.message(ch.t("skill:quivering_palm.player.fail"))
            learn_from_mistake(ch, "quivering_palm")
            set_wait(ch, violence_pulses(ch) * 3)
        else:
            if victim.hit_points_max > ch.hit_points_max * 2 or max_level(victim) > max_level(ch):
                damage(ch, victim, 0)
                return
            if hit_or_miss(ch, victim) and victim.position > Position.DEAD:
                damage(ch, victim, victim.hit_points_max * skill_param(ch, "quivering_palm", "damage_factor"))
            set_wait(ch, violence_pulses(ch))
            apply_affect(ch, "quivering_palm", balance.skills.once_a_week, {})


@command("heroic")
def heroic_cmd(character: Creature, *_: str) -> None:
    """Salva un compagno di gruppo che combatte, buttandoti in prima linea (paladini)."""
    ch = character
    if not _can(ch, "heroic"):
        return
    if check_peaceful(ch, "skill:heroic_rescue.errors.peaceful"):
        return
    if not any(c.fighting for c in ch.room.characters_present):
        ch.message(ch.t("skill:heroic_rescue.errors.no_battle"))
    elif randint(1, 101) > _learned(ch, "heroic_rescue"):
        ch.message(ch.t("skill:heroic_rescue.player.fail"))
        learn_from_mistake(ch, "heroic_rescue")
        set_wait(ch, violence_pulses(ch))
    else:
        for dude in ch.room.characters_present:
            enemy = dude.fighting
            if enemy is not None and enemy is not ch and ch.fighting is not dude and dude is not ch and _same_group(ch, dude):
                ch.room.echo("skill:heroic_rescue.room.done", exclude=[ch], actor=ch, player=ch.name)
                ch.message(ch.t("skill:heroic_rescue.player.charge"))
                ch.qrm(to_me="skill:heroic_rescue.player.done", to_target=(dude, "skill:heroic_rescue.target.done"),
                       params={"target": dude.name})
                stop_fighting(dude)
                stop_fighting(enemy)
                set_fighting(enemy, ch)
                gain = skill_param(ch, "heroic_rescue", "alignment_gain")
                ch.alignment += gain * ((dude.alignment >= balance.alignment.good) + (dude.alignment >= skill_param(ch, "heroic_rescue", "great_alignment")))
                set_wait(dude, violence_pulses(ch) * 2)
                return
        ch.message(ch.t("skill:heroic_rescue.errors.nobody"))


@command("blessing")
def blessing_cmd(character: Creature, target: MaybeCritter = None, *_: str) -> None:
    """Chiedi la benedizione della tua divinita' per un compagno (paladini, una volta ogni tre giorni)."""
    ch = character
    if not _can(ch, "blessing"):
        return
    level = _class_level(ch, "blessing")
    if not is_immortal(ch) and ch.mana_current < level * 2:
        ch.message(ch.t("skill:blessing.errors.mana"))
    elif "blessing" in ch.affects:
        ch.message(ch.t("skill:blessing.errors.once"))
    elif randint(1, 101) > _learned(ch, "blessing"):
        ch.message(ch.t("skill:blessing.player.fail"))
        ch.mana_current = max(0, ch.mana_current - level)
        learn_from_mistake(ch, "blessing")
    elif target is None:
        ch.message(ch.t("skill:blessing.errors.who"))
    else:
        ch.mana_current = max(0, ch.mana_current - level * 2)
        _bless(ch, target, level)


def _bless(ch: Creature, dude: Creature, level: int) -> None:
    factor = (dude is ch) + (dude.alignment > balance.alignment.good) + (dude.alignment == 1000)
    rating = level * ch.alignment // 1000 + factor
    leader = ch.following or ch
    rating += min(skill_param(ch, "blessing", "group_bonus_max"), sum(1 for t in ch.room.characters_present if t is not ch and circle_follow(leader, t)))
    if rating < 0:
        ch.message(ch.t("skill:blessing.player.despised"))
        _cast_free(ch, "blindness", ch, level)
        _cast_free(ch, "paralysis", ch, level)
        return
    if rating == 0:
        ch.message(ch.t("skill:blessing.errors.nobody"))
        return
    for step in balance.blessing_steps:
        if rating > step.above and (step.skip_if is None or step.skip_if not in dude.affects):
            _cast_free(ch, step.spell, dude, level)
    if rating > skill_param(ch, "blessing", "feed_above"):
        for attr in ("hunger", "thirst"):
            if getattr(dude, attr, -1) != -1:
                setattr(dude, attr, balance.character.max_condition)
    if rating > skill_param(ch, "blessing", "heal_above"):
        _cast_free(ch, "heal", dude, level)
        dude.message(dude.t("skill:blessing.target.holy"))
    ch.qrm(to_me="skill:blessing.player.done", to_target=(dude, "skill:blessing.target.done"), to_room="skill:blessing.room.done",
           params={"target": dude.name})
    apply_affect(ch, "blessing", balance.skills.once_a_day * 3, {})
    set_wait(ch, violence_pulses(ch) * 2)


@command("layhands")
def layhands_cmd(character: Creature, target: MaybeCritter = None, *_: str) -> None:
    """Guarisce con l'imposizione delle mani (paladini, una volta al giorno)."""
    ch = character
    if not _can(ch, "layhands"):
        return
    if target is None:
        ch.message(ch.t("skill:lay_on_hands.errors.who"))
    elif "lay_on_hands" in ch.affects:
        ch.message(ch.t("skill:lay_on_hands.errors.once"))
    elif not (wounds := target.hit_points_max - target.hit_points_current):
        ch.message(ch.t("skill:lay_on_hands.errors.not_hurt"))
    elif randint(1, 101) > _learned(ch, "lay_on_hands"):
        ch.message(ch.t("skill:lay_on_hands.player.fail"))
        learn_from_mistake(ch, "lay_on_hands")
        set_wait(ch, violence_pulses(ch))
    else:
        ch.qrm(to_me="skill:lay_on_hands.player.done", to_target=(target, "skill:lay_on_hands.target.done"),
               to_room="skill:lay_on_hands.room.done", params={"target": target.name})
        if target.alignment < 0:
            target.message(target.t("skill:lay_on_hands.target.evil"))
            target.room.echo("skill:lay_on_hands.room.evil", exclude=[target], actor=target, target=target.name)
            return
        healing = _class_level(ch, "layhands") * (skill_param(ch, "lay_on_hands", "good_multiplier") if target.alignment >= balance.alignment.good else 1)
        target.hit_points_current = target.hit_points_max if healing > wounds else target.hit_points_current + healing
        update_pos(target)
        apply_affect(ch, "lay_on_hands", balance.skills.once_a_day, {})
        set_wait(ch, violence_pulses(ch))


@command("warcry")
def warcry_cmd(character: Creature, target: MaybeCritter = None, *_: str) -> None:
    """Un grido di guerra sacro che ferisce il nemico (paladini)."""
    ch = character
    if not ch.is_mob and not has_ability(ch, "warcry"):
        ch.message(ch.t("skill:holy_warcry.errors.class"))
        return
    if ch.alignment < balance.alignment.good:
        ch.message(ch.t("skill:holy_warcry.errors.ashamed"))
        return
    if check_peaceful(ch, "skill:holy_warcry.errors.peaceful"):
        return
    dude = ch.fighting or target
    if dude is None:
        ch.message(ch.t("skill:holy_warcry.errors.nobody"))
    elif is_immortal(dude):
        ch.message(ch.t("skill:holy_warcry.errors.immortal"))
    elif randint(1, 101) > _learned(ch, "holy_warcry"):
        ch.message(ch.t("skill:holy_warcry.player.fail"))
        learn_from_mistake(ch, "holy_warcry")
        set_wait(ch, violence_pulses(ch) * 3)
        set_fighting(dude, ch)
    else:
        level = _class_level(ch, "warcry")
        dif = level - max_level(dude)
        if dif > 19:
            _cast_free(ch, "paralysis", dude, 0)
        dam = int(level * (2.5 if dif > 14 else 2 if dif > 10 else 1.5 if dif > 6 else 1 if dif > -6 else .5 if dif > -11 else 0))
        if saves_spell(dude, "spell"):
            dam //= 2
        ch.qrm(to_me="skill:holy_warcry.player.done", to_target=(dude, "skill:holy_warcry.target.done"),
               to_room="skill:holy_warcry.room.done", params={"target": dude.name})
        damage(ch, dude, dam)
        if not dude.is_dead and ch.fighting is None:
            set_fighting(ch, dude)
        set_wait(ch, violence_pulses(ch) * 3)
