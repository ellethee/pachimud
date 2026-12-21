"""Abilita' del ladro: sneak, hide e steal."""

from typing import TYPE_CHECKING
from pachimud.zone.room.flag_helpers import room_has_flag
from random import randint
from typing import Any

from pachimud.character.classes.abilities import ability_level, classes_of, has_ability
from pachimud.character.equipment import unequip
from pachimud.character.creature import Creature
from pachimud.character.carry import can_carry_number, can_carry_weight
from pachimud.character.enums import Position
from pachimud.character.saving import is_immortal, max_level
from pachimud.common.helpers.target import find_item, get_character_target
from pachimud.fight.combat import (
    ave_level, awake, check_peaceful, has_flag, hit, learn_cap, learn_from_mistake, set_wait, tables, violence_pulses,
)

from pachimud.zone.room.room import is_outside

from .fight_skills import _learned, skill_param
from .registry import command
from pachimud import objectives
from pachimud.config.balance import balance

if TYPE_CHECKING:
    from pachimud.object.object import Object

GROUP = "skills"
GROUP_DESCRIPTION = "Abilita'"


def _has_flag(item: "Object", flag: str) -> bool:
    """L'oggetto ha il flag extra `flag` (`ANTI_THIEF`, `HUM`...), scritto come nei YAML."""
    return any(f.upper().replace("-", "_") == flag for f in item.extra_flags)


def _known(ch: Creature, skill_id: str) -> bool:
    """L'abilita' e' stata praticata o assegnata."""
    return skill_id in getattr(ch, "known_skill_ids", ()) or getattr(ch, "skill_percentages", {}).get(skill_id, 0) > 0


def _outdoors_only(ch: Creature, skill_id: str) -> bool:
    """Una classe di `ch` usa l'abilita' solo all'aperto (`outdoors_only` della classe: il ranger `sneak` e `hide`, il barbaro `hide`)."""
    return any(skill_id in cls.outdoors_only for cls in classes_of(ch).values())


@command("sneak")
def sneak_cmd(character: Creature, *_: str) -> None:
    """Muoviti senza farti sentire (si toglie ripetendo il comando; dura quanto il livello da ladro, in tick)."""
    ch = character
    if ch.is_affected("SNEAK"):
        ch.affects.pop("SNEAK", None)
        ch.hidden = False
        ch.message(ch.t("skill:sneak.player.stopped"))
    elif not _known(ch, "sneak"):
        ch.message(ch.t("skill:sneak.errors.untrained"))
    elif ch.mounted_on:
        ch.message(ch.t("skill:sneak.errors.mounted"))
    elif _outdoors_only(ch, "sneak") and not is_outside(ch.room):
        ch.message(ch.t("skill:sneak.errors.outdoors"))
    elif not ch.is_affected("SILENCE") and any(_has_flag(o, "ANTI_THIEF") for o in ch.equipped.values()):
        ch.message(ch.t("skill:sneak.errors.anti_thief"))
    elif not ch.is_affected("SILENCE") and any(_has_flag(o, "HUM") for o in (*ch.equipped.values(), *ch.inventory)):
        ch.message(ch.t("skill:sneak.errors.hum"))
    else:
        ch.message(ch.t("skill:sneak.player.try"))
        bonus = tables(ch).sneak(ch.dexterity) if ch.dexterity else 0
        if randint(1, 101) > min(100, _learned(ch, "sneak")) + bonus:
            learn_from_mistake(ch, "sneak", silent=True)
        else:
            ch.affects["SNEAK"] = max(1, ability_level(ch, "thievery") or max_level(ch))
        set_wait(ch, violence_pulses(ch))


@command("hide")
def hide_cmd(character: Creature, *_: str) -> None:
    """Nasconditi nell'ombra: resti nascosto fino al comando successivo."""
    ch = character
    ch.hidden = False
    if not has_ability(ch, "hide"):
        ch.message(ch.t("skill:hide.errors.untrained"))
    elif ch.mounted_on:
        ch.message(ch.t("skill:hide.errors.mounted"))
    elif _outdoors_only(ch, "hide") and not is_outside(ch.room):
        ch.message(ch.t("skill:hide.errors.outdoors"))
    else:
        ch.message(ch.t("skill:hide.player.try"))
        bonus = tables(ch).hide(ch.dexterity) if ch.dexterity else 0
        if randint(1, 101) > min(100, _learned(ch, "hide")) + bonus:
            learn_from_mistake(ch, "hide", silent=True)
        else:
            ch.hidden = True
        set_wait(ch, violence_pulses(ch))


def _carries(ch: Creature, weight: int) -> bool:
    """C'e' posto per un altro oggetto di peso `weight`."""
    count = len(ch.inventory) + 1
    total = sum(o.weight for o in (*ch.inventory, *ch.equipped.values())) + weight
    return count < can_carry_number(ch.dexterity, ch.level) and total < can_carry_weight(ch.strength, ch.level)


def _steal_denied(ch: Creature, victim: Creature | None) -> bool:
    """I controlli di `steal` prima del tentativo; avvisa e ritorna vero se non si puo' rubare a `victim`."""
    if victim is None:
        ch.message(ch.t("skill:steal.errors.usage"))
    elif victim is ch:
        ch.message(ch.t("skill:steal.errors.self"))
    elif is_immortal(victim) and not is_immortal(ch):
        ch.message(ch.t("skill:steal.errors.god"))
    elif room_has_flag(ch.room, "NO_STEAL") and not is_immortal(ch):  # stanza dove non si ruba
        ch.message(ch.t("skill:steal.errors.no_steal"))
    elif check_peaceful(ch):  # `check_peaceful`
        pass
    elif getattr(victim, "player", 1) is None and not victim.is_mob:  # link dead
        ch.message(ch.t("skill:sending.errors.linkdead"))
    else:
        return False
    return True


def _steal_percent(ch: Creature, victim: Creature) -> int:
    """Il tiro di `steal`: piu' e' basso meglio e'; sempre riuscito contro un dormiente o da implementor, mai contro oltre il livello 50."""
    percent = randint(1, 101) - (tables(ch).pocket(ch.dexterity) if ch.dexterity else 0)
    if victim.position < Position.SLEEPING or max_level(ch) >= balance.levels.implementor:
        percent = -1
    percent += ave_level(victim)
    if max_level(victim) > balance.levels.max_mortal and max_level(ch) < balance.levels.implementor:
        percent = 101
    return percent


def _steal_coins(ch: Creature, victim: Creature, percent: int) -> tuple[bool, bool]:
    """Ruba le monete: (scoperto, riuscito)."""
    learned = _learned(ch, "steal")
    if awake(victim) and percent > learned:
        ch.message(ch.t("skill:steal.player.oops"))
        victim.message(victim.t("skill:steal.target.caught_gold", player=ch.name))
        ch.room.echo("skill:steal.room.gold", exclude=[ch, victim], actor=ch, player=ch.name, target=victim.name)
        skills = getattr(ch, "skill_percentages", None)
        if skills is not None and 0 < learned < learn_cap(ch):  # impara sempre, senza probabilita'
            skills["steal"] = learned + 1
        return True, False
    gold = min(randint(skill_param(ch, "steal", "gold_min"), skill_param(ch, "steal", "gold_max")), victim.gold * randint(1, skill_param(ch, "steal", "gold_percent")) // 100)
    if gold <= 0:
        ch.message(ch.t("skill:steal.player.no_gold"))
        return False, False
    victim.gold -= gold
    ch.gold += gold
    ch.message(ch.t("skill:steal.player.bingo", gold=gold))
    if victim.is_mob and max_level(victim) >= balance.levels.adept:  # MANOLESTA: monete a un mob di livello minimo adepto

        objectives.add(ch, "adept_coin_thefts")
    return False, True


def _steal_worn(ch: Creature, victim: Creature, worn: tuple[Any, Any]) -> bool:
    """Ruba un oggetto indossato (solo da chi e' stordito o peggio); ritorna se e' riuscito."""
    if victim.position > Position.STUNNED:
        ch.message(ch.t("skill:steal.errors.worn"))
        return False
    unequip(victim, worn[0])
    ch.inventory.append(worn[1])
    ch.message(ch.t("skill:steal.player.unequip", item=worn[1].short_description))
    return True


def _steal_item(ch: Creature, victim: Creature, what: str, percent: int) -> tuple[bool, bool]:
    """Ruba un oggetto dall'inventario o indossato: (scoperto, riuscito)."""
    item = find_item(victim.inventory, what)
    if item is None:
        worn = next(((p, o) for p, o in victim.equipped.items() if any(k.startswith(what) for k in o.keywords.lower().split())), None)
        if worn is None:
            ch.message(ch.t("skill:steal.errors.no_item", target=victim.name))
            return False, False
        return False, _steal_worn(ch, victim, worn)
    if "NODROP" in (f.upper() for f in item.extra_flags) and not is_immortal(ch):
        ch.message(ch.t("skill:steal.errors.cursed"))
        return False, False
    percent += item.weight
    if awake(victim) and percent > min(100, _learned(ch, "steal")):
        ch.message(ch.t("skill:steal.player.fumbled"))
        learn_from_mistake(ch, "steal")
        victim.message(victim.t("skill:steal.target.caught", player=ch.name))
        ch.room.echo("skill:steal.room.item", exclude=[ch, victim], actor=ch, player=ch.name, target=victim.name)
        return True, False
    if not _carries(ch, item.weight):
        ch.message(ch.t("skill:steal.errors.too_heavy"))
        return False, False
    victim.inventory.remove(item)
    ch.inventory.append(item)
    ch.message(ch.t("skill:steal.player.got_it"))
    return False, True


@command("steal")
def steal_cmd(character: Creature, *args: str) -> None:
    """Ruba un oggetto (o `coins`) a qualcuno nella stanza: `steal <oggetto|coins> <vittima>`."""
    ch = character
    if not has_ability(ch, "thievery"):
        ch.message(ch.t("skill:steal.errors.not_thief"))
        return
    if ch.mounted_on:
        ch.message(ch.t("skill:sneak.errors.mounted"))
        return
    if len(args) < 2:
        ch.message(ch.t("skill:steal.errors.usage"))
        return
    victim = get_character_target(ch, args[1])
    if _steal_denied(ch, victim) or victim is None:
        return
    set_wait(ch, violence_pulses(ch) * 2)
    if not victim.is_mob and max_level(ch) < 2:
        ch.message(ch.t("skill:steal.errors.too_low"))
        return
    percent = _steal_percent(ch, victim)
    what = args[0].lower()
    if what in ("coins", "gold", "monete", "oro"):
        caught, stolen = _steal_coins(ch, victim, percent)
    else:
        caught, stolen = _steal_item(ch, victim, what, percent)
    if stolen and not victim.is_mob and not ch.is_mob and not is_immortal(ch):
        ch.alignment = max(-1000, ch.alignment - skill_param(ch, "steal", "alignment_loss"))
    if caught and victim.is_mob and awake(victim) and not has_flag(victim, "NICE_THIEF") and not ch.hidden:
        hit(victim, ch)
