"""Abilita' di combattimento: backstab, rescue e assist. `kick` e `bash` sono in YAML (`action:` di `skills/kick.yaml` e
`skills/bash.yaml`, eseguite da `skill/actions.py`; `docs/abilita-yaml.md`)."""

from random import randint

from pachimud.config.balance import balance
from pachimud.character.classes.abilities import ability_level, has_ability
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.character.race.kinds import KINDS, is_kind
from pachimud.character.saving import is_immortal, max_level
from pachimud.fight.combat import (
    attackers, awake, check_peaceful, damage, group_members, has_flag, hit, learn_from_mistake, set_fighting, set_wait, stop_fighting,
    tables,
    violence_pulses,
)
from pachimud.object.enums import ObjectWearPosition

from .args import Critter
from .registry import command

GROUP = "fight"
GROUP_DESCRIPTION = "Combattimento"


def _can(ch: Creature, ability: str) -> bool:
    """Un mob no, un giocatore solo se una sua classe ha la capacita' (`abilities:` della classe: controllo sulla classe)."""
    if not ch.is_mob and has_ability(ch, ability):
        return True
    ch.message(ch.t("fight.skill.wrong_class"))
    return False


def too_big(ch: Creature, victim: Creature) -> bool:
    """Un mob enorme si pugnala e si butta a terra solo se si e' giganti; non si sposta con la mente."""
    return victim.is_mob and has_flag(victim, "HUGE") and not is_kind(ch, "giant")


def skill_param(ch: Creature, skill_id: str, key: str) -> int:
    """Il numero `key` del blocco `params:` del YAML dell'abilita' `skill_id`; manca il file o la voce: `KeyError` con il nome."""
    skill = ch.srv.skill_manager.skills.get(skill_id)
    if skill is None or key not in skill.params:
        raise KeyError(f"{skill_id}: manca params.{key} nel file dell'abilita'")
    return skill.params[key]


def _learned(ch: Creature, skill_id: str) -> int:
    """La percentuale dell'abilita' (un immortale la ha sempre al massimo)."""
    return 100 if is_immortal(ch) else getattr(ch, "skill_percentages", {}).get(skill_id, 0)


def _target(ch: Creature, target: Creature | None) -> Creature | None:
    """Il bersaglio indicato o, in combattimento, l'avversario; avvisa se manca o se e' se stessi."""
    victim = target or ch.fighting
    if victim is None:
        ch.message(ch.t("fight.skill.no_target"))
    elif victim is ch:
        ch.message(ch.t("fight.skill.self"))
        return None
    return victim


def _lore_bonus(ch: Creature, victim: Creature) -> int:
    """Conoscere il tipo di creatura (abilita' `consider <tipo>`) da' +1 al moltiplicatore sopra il 40% e
    un altro +1 sopra il 74% (per `consider other` conta la meta' della percentuale)."""
    percent = getattr(ch, "skill_percentages", {})
    learn = max((percent.get(f"consider_{k}", 0) // (2 if k == "other" else 1) for k in KINDS if is_kind(victim, k)), default=0)
    bonus = (learn > 40) + (learn > 74)
    if bonus:
        ch.message(ch.t("fight.skill.lore_bonus"))
    return bonus


def _avoids_back_attack(ch: Creature, victim: Creature) -> bool:
    """Abilita' `avoid back attack`: chi sta in piedi e la ha puo' accorgersi dell'attacco alle spalle e evitarlo (e allora
    inizia lo scontro); altrimenti non se ne accorge e puo' imparare dall'errore."""
    learned = getattr(victim, "skill_percentages", {}).get("avoid_back_attack", 0)
    if not learned or victim.position <= Position.SITTING:
        return False
    if randint(1, 101) < learned:
        ch.qrm(to_me=None, to_target=(victim, "skill:avoid_back_attack.avoided.victim"), to_room="skill:avoid_back_attack.avoided.room")
        for a, b in ((victim, ch), (ch, victim)):
            if a.fighting is None and not a.is_dead:
                set_fighting(a, b)
        return True
    ch.qrm(to_me=None, to_target=(victim, "skill:avoid_back_attack.missed.victim"), to_room="skill:avoid_back_attack.missed.room")
    learn_from_mistake(victim, "avoid_back_attack")
    return False


@command("backstab")
def backstab_cmd(character: Creature, target: Critter, *_: str) -> None:
    """Colpisce alle spalle con un'arma da taglio o da punta: solo i ladri, solo fuori dal combattimento."""
    ch = character
    if check_peaceful(ch) or not _can(ch, "backstab") or (victim := _target(ch, target)) is None:
        return
    weapon = ch.equipped.get(ObjectWearPosition.WIELD)
    if weapon is None:
        ch.message(ch.t("skill:backstab.errors.no_weapon"))
    elif getattr(weapon.proto, "weapon_type", None) not in balance.combat.stab_weapon_types:
        ch.message(ch.t("skill:backstab.errors.wrong_weapon"))
    elif ch.fighting or ch.mounted_on or attackers(ch):
        ch.message(ch.t("skill:backstab.errors.busy"))
    elif attackers(victim) >= 3:
        ch.message(ch.t("fight.skill.no_space"))
    elif too_big(ch, victim):
        ch.message(ch.t("skill:backstab.errors.too_big", target=victim.name))
    elif _avoids_back_attack(ch, victim):
        return
    else:
        base = 4 if not victim.fighting else 0
        learned = _learned(ch, "backstab")
        if learned > 0 and randint(1, 101) <= min(100, learned):
            if victim.is_mob and max_level(victim) >= balance.levels.adept:  # IMPALATORE: mob di livello minimo adepto
                from pachimud import objectives

                objectives.add(ch, "adept_backstabs")
            mult = tables(ch).backstab(ability_level(ch, "backstab") or max_level(ch)) + _lore_bonus(ch, victim)
            hit(ch, victim, hitroll=base, multiplier=mult)
        else:
            learn_from_mistake(ch, "backstab")
            if awake(victim):
                damage(ch, victim, 0)
            else:
                hit(ch, victim, hitroll=base + 2)
        set_wait(ch, violence_pulses(ch) * 2)


@command("rescue")
def rescue_cmd(character: Creature, target: Critter, *_: str) -> None:
    """Salva un compagno: prendi il suo posto contro chi lo sta combattendo."""
    ch = character
    if check_peaceful(ch, "skill:rescue.errors.peaceful") or not _can(ch, "rescue") or (ally := _target(ch, target)) is None:
        return
    enemy = next((c for c in ch.room.characters_present if c.fighting is ally), None)
    if ch.fighting is ally or ally.mounted_on or attackers(ally) >= 3:
        ch.message(ch.t("fight.skill.no_space"))
    elif enemy is None:
        ch.message(ch.t("skill:rescue.errors.nobody", target=ally.name))
    elif randint(1, 101) > _learned(ch, "rescue"):
        ch.message(ch.t("skill:rescue.player.fail"))
        learn_from_mistake(ch, "rescue")
        set_wait(ch, violence_pulses(ch))
    else:
        ch.qrm(to_me="skill:rescue.player.done", to_target=(ally, "skill:rescue.target.done"),
               to_room="skill:rescue.room.done")
        if enemy.is_mob and not ally.is_mob and max_level(enemy) >= balance.levels.adept and ally.hit_points_current * 10 < ally.hit_points_max and ally in group_members(ch):
            from pachimud import objectives  # SOCCORRITORE: compagno di gruppo sotto il 10% contro un mob adepto

            objectives.add(ch, "adept_group_rescues")
        for c in (ally, enemy, ch):
            stop_fighting(c)
        set_fighting(ch, enemy)
        set_fighting(enemy, ch)
        set_wait(ally, violence_pulses(ch) * 2)


@command("assist")
def assist_cmd(character: Creature, target: Critter, *_: str) -> None:
    """Aiuta un compagno attaccando chi lo sta combattendo. L'attesa colpisce l'aiutato, non chi aiuta."""
    ch = character
    if check_peaceful(ch, "commands.fight.assist.errors.peaceful") or (ally := _target(ch, target)) is None:
        return
    enemy = ally.fighting
    if ch.fighting:
        ch.message(ch.t("commands.fight.assist.errors.busy"))
    elif enemy is None or enemy.room is not ch.room:
        ch.message(ch.t("commands.fight.assist.errors.nobody", target=ally.name))
    elif attackers(enemy) >= 6:
        ch.message(ch.t("fight.skill.no_space"))
    else:
        hit(ch, enemy)
        set_wait(ally, violence_pulses(ch) + 2)
