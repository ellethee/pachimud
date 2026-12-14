"""Tipi di danno e resistenze: vulnerabilita', resistenza e immunita' della razza e degli effetti attivi."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.classes.abilities import classes_of
from pachimud.character.equipment import mods_mask
from pachimud.character.progression import band_value, progression_of
from pachimud.character.saving import max_level
from pachimud.character.race.enums import ResistanceFlags

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object

ELEMENTS = {
    "fire": ResistanceFlags.FIRE, "elec": ResistanceFlags.LIGHTNING, "cold": ResistanceFlags.COLD, "energy": ResistanceFlags.ENERGY,
    "acid": ResistanceFlags.ACID, "poison": ResistanceFlags.POISON, "drain": ResistanceFlags.NEGATIVE,
    "blunt": ResistanceFlags.BASH, "pierce": ResistanceFlags.PIERCE, "slash": ResistanceFlags.SLASH,
}
"""`element` di una magia (o di un attacco) -> il `ResistanceFlags` che conta."""
ATTACK_ELEMENTS = {"stab": "pierce", "pierce": "pierce", "sting": "pierce", "slash": "slash", "whip": "slash", "cleave": "slash",
                   "claw": "slash", "strike": "pierce"}
"""Tipo di attacco dell'arma -> `element`; ogni altro (`hit`, `smash`, `crush`, `bite`...) e' contundente."""


def attack_element(attack: str) -> str:
    """L'`element` di un attacco fisico: `pierce`, `slash` o `blunt`."""
    return ATTACK_ELEMENTS.get(attack, "blunt")


def resist_flags(victim: Creature, kind: str) -> ResistanceFlags:
    """I `ResistanceFlags` che `victim` ha per `kind` (`immunity`, `resistance` o `vulnerability`): quelli della razza, del prototipo
    del mob e degli oggetti e magie attivi (`m_immune`, `immune`, `susc`). E' quello che
    si leggono da immunita', resistenze e vulnerabilita' della creatura."""
    race = victim.race_def
    none = ResistanceFlags(0)
    applied = {"immunity": "m_immune", "resistance": "immune", "vulnerability": "susc"}[kind]
    return (getattr(race, kind, none) if race else none) | getattr(victim, kind, none) | mods_mask(victim, applied)


def pre_proc_dam(victim: Creature, element: str | None, dam: int) -> int:
    """Chi e' vulnerabile (`vulnerability` della razza o `susc` degli effetti) prende il doppio; chi e' resistente
    (`resistance` della razza o `immune` degli effetti) la meta'; chi e' immune (`immunity` della razza o
    `m_immune`) nulla (-1). Un `element` sconosciuto o assente non cambia il danno."""
    flag = ELEMENTS.get(element or "")
    if flag is None:
        return dam
    if flag in resist_flags(victim, "vulnerability"):
        dam <<= 1
    if flag in resist_flags(victim, "resistance"):
        dam >>= 1
    if flag in resist_flags(victim, "immunity"):
        return -1
    return dam


def weapon_immunity(victim: Creature) -> int:
    """-1 se non ha immunita' alle armi, 0 se servono armi magiche, 1-4 se serve almeno quel bonus
    (serve un'arma con almeno quel bonus); il valore sta nel prototipo del mob (`weapon_immunity`)."""
    value = getattr(victim, "weapon_immunity", None)
    return -1 if value is None else int(value)


def to_hit_bonus(ch: Creature, bare_handed: bool) -> int:
    """Il bonus al colpire "equivalente" (`tables/progression.yaml`), con la fascia della classe (`to_hit_bonus.<classe>`): una classe `to_hit_bonus: always` (il barbaro) lo ha sempre, una
    `bare_hands` (il monaco) solo a mani nude; a mani nude chi non ha una classe `bare_hands` ha la fascia `other` al livello piu' alto.
    Vale il migliore."""
    bands = progression_of(ch).to_hit_bonus
    own = {mode: [band_value(bands.get(cid, []), ch.levels.get(cid, 0)) for cid, cls in classes_of(ch).items() if cls.to_hit_bonus == mode]
           for mode in ("always", "bare_hands")}
    bonus = max(own["always"], default=0)
    if bare_handed:
        bonus = max(bonus, *own["bare_hands"]) if own["bare_hands"] else max(bonus, band_value(bands.get("other", []), max_level(ch)))
    return bonus


def weapon_check(ch: Creature, victim: Creature, weapon: Object | None, dam: int) -> int:
    """Un mob immune alle armi non magiche ignora il colpo di chi non e' abbastanza forte. A mani nude o se
    attacca un mob conta il livello (`(immunita' + 1)^2 + 6`); con un'arma il suo bonus (`HITROLL` + `HITNDAM`). Un giocatore
    vale almeno il suo `to_hit_bonus` (a mani nude solo quello). Avvisa chi attacca e ritorna il danno (0 se ignorato)."""
    need = weapon_immunity(victim)
    if need < 0:
        return dam
    if ch.is_mob:
        if max_level(ch) > (need + 1) ** 2 + 6:
            return dam
        ch.message(ch.t("fight.weapon_immune.level", target=victim.name))
        return 0
    total = to_hit_bonus(ch, weapon is None)
    if weapon is not None:
        total = max(total, sum(weapon.affects.get(k, 0) + weapon.affects.get(f"APPLY_{k}", 0) for k in ("HITROLL", "HITNDAM")))
    if total > need:
        return dam
    ch.message(ch.t("fight.weapon_immune.ignored", target=victim.name))
    return 0


def holds_immune(ch: Creature) -> bool:
    """`IS_IMMUNE(ch, IMM_HOLD)`: dal `hold_immune_level` della classe (il monaco dall'11) si ignorano `haste` e `slow`."""
    return any(cls.hold_immune_level is not None and ch.levels.get(cid, 0) >= cls.hold_immune_level for cid, cls in classes_of(ch).items())
