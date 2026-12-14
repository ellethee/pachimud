"""Chi risponde di un'uccisione e uscita silenziosa dal gioco: due helper del nucleo usati da invasioni, obiettivi ed estensioni (taglie, sfide)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.fight.combat import stop_all_fighting_with

if TYPE_CHECKING:
    from pachimud.character.creature import Creature


def responsible(killer: Creature | None) -> Character | None:
    """Chi risponde di un'uccisione: il giocatore stesso o, se ha ucciso un seguace, il suo padrone."""
    if isinstance(killer, Character) and killer.player is not None:
        return killer
    master = getattr(killer, "following", None)
    if killer is not None and getattr(killer, "is_mob", False) and killer.is_affected("CHARM") and isinstance(master, Character):
        return master
    return None


def vanish(mob: Any) -> None:
    """Il mob lascia il gioco senza cadavere."""
    if mob.room is not None and not mob.room.is_void:
        stop_all_fighting_with(mob)
        mob.room.characters_present.remove(mob)
    mob.detach()
    mob.room = None
    mob.position = Position.DEAD
    if manager := getattr(mob.srv, "mob_manager", None):
        manager.mobs.pop(getattr(mob, "instance_id", None), None)
