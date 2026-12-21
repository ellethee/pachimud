"""`energy drain`: toglie un livello a un giocatore, e a un mob un livello di punti ferita
ed esperienza (che va a chi lancia). `protection from energy drain` mette `immune: NEGATIVE`.

shortcut: l'immunita' al risucchio e' il `NEGATIVE` dei flag di razza; il titolo non si ricalcola (il titolo segue il livello da solo)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.creature import is_mob, is_player
from pachimud.character.equipment import mods_mask
from pachimud.character.race.enums import ResistanceFlags
from pachimud.character.saving import is_immortal, max_level, saves_spell
from pachimud.skill.handlers import spell_handler
from pachimud.character.leveling import drop_level
from pachimud.fight.combat import damage

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill

DRAIN = ResistanceFlags.NEGATIVE


def _flags(ch: Creature, kind: str) -> bool:
    """Se `ch` ha `NEGATIVE` in `immunity`/`m_immune` (`kind="m"`) o in `resistance`/`immune` (`kind="r"`): razza ed effetti."""
    race = ch.race_def
    if kind == "m":
        return bool((race.immunity if race else 0) & DRAIN or mods_mask(ch, "m_immune") & DRAIN)
    return bool((race.resistance if race else 0) & DRAIN or mods_mask(ch, "immune") & DRAIN)


def _lose_level(victim: Creature, gainer: Creature) -> None:
    """Un giocatore perde un livello (`drop_level` nella sua classe migliore); un mob un livello di punti ferita e di
    esperienza (che va a `gainer`) e prende `+1` di tiro per colpire (`hitroll+1`, che per lui e' un bonus)."""

    if is_player(victim):
        levels = victim.levels
        if levels:
            drop_level(victim, max(levels, key=lambda c: levels[c]))
        return
    lv = max(1, max_level(victim))
    tmp = victim.hit_points_max // lv
    victim.hit_points_max -= tmp
    victim.hit_points_current -= tmp
    exp = victim.experience // lv
    gainer.experience += exp
    victim.experience -= exp
    if is_mob(victim):  # per un giocatore `thac0` non e' un campo: il valore e' quello della classe
        victim.thac0 -= 1


@spell_handler("energy_drain")
def energy_drain(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Se il tiro salvezza fallisce chi lancia perde `alignment_loss` di allineamento; un bersaglio di livello 1
    muore, un immortale se la ride, un altro perde energia (salvo l'immunita': allora l'incantesimo si ritorce contro chi lancia
    se non e' immune a sua volta)."""

    if saves_spell(target, "spell"):
        damage(caster, target, 0, skill)  # manca
        return
    if not is_immortal(caster):
        caster.alignment = max(-1000, caster.alignment - skill.param("alignment_loss"))
    if max_level(target) <= 1:
        damage(caster, target, skill.param("kill_damage"), skill)
    elif is_immortal(target):
        target.message(target.t(f"skill:{skill.skill_id}.puny"))
    elif not _flags(target, "m") or (_flags(target, "r") and not saves_spell(target, "spell")):
        target.message(target.t(f"skill:{skill.skill_id}.drained"))
        damage(caster, target, 2, skill)
        if not target.is_dead:
            _lose_level(target, caster)
    elif not _flags(caster, "m"):
        caster.message(caster.t(f"skill:{skill.skill_id}.backfire"))
        damage(caster, target, 1, skill)
        if not caster.is_dead:
            _lose_level(caster, caster)
    else:
        caster.message(caster.t(f"skill:{skill.skill_id}.utterly"))
