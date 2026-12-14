"""Far uscire un mob dal gioco senza ucciderlo (cavalcatura rimandata ai box, mercenario congedato)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.enums import Position

if TYPE_CHECKING:
    from pachimud.mob.mob import Mob


def extract_mob(mob: Mob) -> None:
    """Scioglie seguiti, seguaci e cavaliere, toglie il mob dalla stanza e dal giro dei mob."""
    from pachimud.fight.combat import stop_all_fighting_with  # in funzione: rompe un ciclo di import

    room = mob.room
    if room is not None and not room.is_void:
        stop_all_fighting_with(mob)
    mob.fighting = None
    mob.detach()
    if manager := getattr(mob.srv, "mob_manager", None):
        manager.mobs.pop(getattr(mob, "instance_id", None), None)
    mob.position = Position.DEAD
    if room is not None and not room.is_void:
        room.characters_present.remove(mob)
        mob.room = None
