"""Le `spec_proc` dei mob che si ricavano dal nome (`docs/contenuti.md`, «Procedure speciali»)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.spec.registry import mob_special, room_special

if TYPE_CHECKING:
    from pachimud.character.creature import Creature


@mob_special("velenoso")
def velenoso(mob: Creature, event: str, **ctx: Any) -> bool:
    """Un mob che combatte, a ogni giro morde l'avversario e gli lancia `poison` (col tiro salvezza della magia)."""
    from pachimud.skill.effects import run_effects  # in funzione: rompe un ciclo di import

    victim = mob.fighting
    if event != "fight" or victim is None or victim.room is not mob.room or mob.srv is None:
        return False
    manager = getattr(mob.srv, "skill_manager", None)
    skill = manager.skills.get("poison") if manager else None
    if skill is None:
        return False
    mob.qrm(to_target=(victim, "spec.velenoso.victim"), to_room="spec.velenoso.room")
    run_effects(skill, mob, victim, mob.level)
    return True


@mob_special("guardia_cittadina")
def guardia_cittadina(mob: Creature, event: str, **ctx: Any) -> bool:
    """Una guardia libera che vede nella stanza un giocatore segnato come assassino (`PLR_KILLER`) lo attacca."""
    from pachimud.character.saving import no_hassle  # in funzione: rompe un ciclo di import
    from pachimud.fight import combat  # in funzione: rompe un ciclo di import
    from pachimud.zone.room.room import can_see  # in funzione: rompe un ciclo di import

    if event != "pulse":
        return False
    target = next((c for c in mob.room.characters_present if getattr(c, "is_player_killer", False) and not no_hassle(c)
                   and can_see(mob, c)), None)
    if target is None:
        return False
    mob.room.echo("spec.guardia_cittadina.room", exclude=[mob], actor=mob, player=mob.name)
    combat.hit(mob, target)
    return True

