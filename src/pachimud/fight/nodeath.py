"""Stanza `NO_DEATH`: chi sarebbe morto in una stanza con questo flag torna a meta' dei punti ferita e scappa."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.enums import Position
from pachimud.zone.room.flag_helpers import room_has_flag

if TYPE_CHECKING:
    from pachimud.character.creature import Creature


def saved_by_room(victim: Creature) -> bool:
    """Se `victim` e' in una stanza `NO_DEATH` non muore: guarisce a meta' dei PF, smette di combattere e fugge. `True` se e' stato salvato."""
    room = getattr(victim, "room", None)
    if room is None or getattr(room, "is_void", False) or not room_has_flag(room, "NO_DEATH"):
        return False
    from pachimud.fight.combat import flee, stop_all_fighting_with  # in funzione: rompe un ciclo di import

    victim.hit_points_current = max(1, victim.hit_points_max // 2)
    victim.position = Position.STANDING
    stop_all_fighting_with(victim)
    victim.fighting = None
    victim.qrm(to_me="fight.no_death.you", to_room="fight.no_death.room")
    flee(victim)
    return True
