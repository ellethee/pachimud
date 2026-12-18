"""Handler delle magie non descrivibili in YAML: fulmine a catena, vedi allineamento,
individua veleno, scaccia, calma e incanta armatura. I testi stanno nei file YAML delle magie (`messages`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.creature import is_mob
from pachimud.character.race.kinds import is_kind
from pachimud.character.saving import MAX_IMMORT, MAX_MORT, max_level, saves_spell
from pachimud.common.helpers.dice import roll
from pachimud.config.balance import balance
from pachimud.fight.combat import damage, flee, hit_or_miss
from pachimud.skill.effects import _area, _tell
from pachimud.skill.handlers import object_handler, spell_handler

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object
    from pachimud.skill.schema.loader_skill import LoaderSkill

ALIGNMENT_STEPS = (700, 350, 100, 25, -25, -100, -350, -700)
"""Le soglie di `know alignment`: sopra la prima `align.0`, ... sotto l'ultima `align.8`."""
NO_FURTHER = ("ARMOR", "SAVE_ALL", "SAVING_PARA", "SAVING_ROD", "SAVING_PETRI", "SAVING_BREATH", "SAVING_SPELL")
"""Gli `affects` che dicono che un'armatura e' gia' stata incantata."""


@spell_handler("chain_lightning")
def chain_lightning(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Il bersaglio subisce `dice(livello, 6)`; se sopravvive il fulmine salta su chi, nella stanza, non
    e' del gruppo ne' immortale, con un dado in meno a ogni salto."""
    damage(caster, target, roll(level, 6), skill)
    if target.is_dead:
        return
    jump = level - 1
    for victim in _area(caster):
        if victim is not target and not victim.is_dead and jump > 0:
            damage(caster, victim, roll(jump, 6), skill)
            jump -= 1


@spell_handler("know_alignment")
def know_alignment(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Una frase sull'allineamento del bersaglio, da `align.0` (santo) a `align.8` (non si dice nulla)."""
    step = sum(1 for limit in ALIGNMENT_STEPS if target.alignment <= limit)
    caster.message(caster.t(f"skill:{skill.skill_id}.align.{step}", target=target.name))


@spell_handler("detect_poison")
def detect_poison(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`detect poison` su una creatura: chi lancia sente se il bersaglio (o lui stesso) e' avvelenato."""
    poisoned = target.is_affected("POISON") or getattr(target, "poison_ticks", 0) > 0
    who = "self" if target is caster else "other"
    caster.message(caster.t(f"skill:{skill.skill_id}.{who}.{'poisoned' if poisoned else 'healthy'}", target=target.name))


@spell_handler("turn_undead")
def turn_undead(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Solo i non morti; con `diff = livello - livello del bersaglio` > 0 ha `diff` tiri salvezza per
    resistere, il primo fallito lo fa fuggire; se li supera tutti ride di chi lancia."""
    if not is_kind(target, "undead"):
        caster.qrm(to_me=f"skill:{skill.skill_id}.not_undead.you", to_target=(target, f"skill:{skill.skill_id}.not_undead.victim"),
                   to_room=f"skill:{skill.skill_id}.not_undead.room")
        return
    diff = level - max_level(target)
    if diff <= 0:
        _tell(skill, "powerless", caster, target=target.name)
        return
    for _ in range(diff):
        if not saves_spell(target, "spell"):
            caster.qrm(to_me=f"skill:{skill.skill_id}.forced.you", to_target=(target, f"skill:{skill.skill_id}.forced.victim"),
                       to_room=f"skill:{skill.skill_id}.forced.room")
            flee(target)
            return
    caster.qrm(to_me=f"skill:{skill.skill_id}.laughs.you", to_target=(target, f"skill:{skill.skill_id}.laughs.victim"),
               to_room=f"skill:{skill.skill_id}.laughs.room")


@spell_handler("calm")
def calm(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Un mob aggressivo perde `AGGRESSIVE` se la magia lo colpisce; tutti gli altri si sentono calmi."""
    flags = {f.upper() for f in getattr(target, "flags", ())}
    if is_mob(target) and "AGGRESSIVE" in flags:
        if hit_or_miss(caster, target):
            target.flags[:] = [f for f in target.flags if f.upper() != "AGGRESSIVE"]
            _tell(skill, "peace", caster)
    else:
        _tell(skill, "calm", target)


@object_handler("enchant_armor")
def enchant_armor(skill: LoaderSkill, caster: Creature, obj: Object, level: int) -> None:
    """A un'armatura non magica con due `affects` liberi da' `ARMOR` (CA migliore col livello) e
    `SAVE_ALL` (dal 31), poi la lega all'allineamento di chi la incanta."""
    flags = {f.upper() for f in obj.extra_flags}
    if obj.proto.object_type != "ARMOR" or "MAGIC" in flags:
        return
    affects = dict(obj.affects)
    if any(k.removeprefix("APPLY_") in NO_FURTHER for k in affects):
        _tell(skill, "no_further", caster)
        return
    if balance.objects.max_affects - len(affects) < 2:
        _tell(skill, "no_slot", caster)
        return
    armor = -(1 + (level > 20) + (level > 40) + (level > MAX_MORT) + (level >= MAX_IMMORT))
    save = -((level > 30) + (level > MAX_MORT) + (level >= MAX_IMMORT))
    obj.overrides["affects"] = {**affects, "ARMOR": armor, "SAVE_ALL": save}
    added = ["MAGIC"]
    if caster.alignment >= balance.alignment.good:
        added += ["ANTI_EVIL", "ANTI_NEUTRAL"]
        color = "blue"
    elif caster.alignment <= balance.alignment.evil:
        added += ["ANTI_GOOD", "ANTI_NEUTRAL"]
        color = "red"
    else:
        added += ["ANTI_GOOD", "ANTI_EVIL"]
        color = "yellow"
    obj.state["extra_flags"] = [*obj.state.get("extra_flags", []), *(f for f in added if f not in flags)]
    caster.message(caster.t(f"skill:{skill.skill_id}.glow_{color}", object=obj.short_description))
