"""Le spec_proc delle taglie: `cacciatore_di_taglie` (mob) e `guarnigione` (stanza del riscatto)."""

from __future__ import annotations

from typing import Any

from pachimud.api import mob_special, room_special
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.extras.bounty import service as bounty
from pachimud.fight import combat
from pachimud.fight.responsible import vanish
from pachimud.zone.pathfinding import find_path


@mob_special("cacciatore_di_taglie")
def cacciatore_di_taglie(mob: Creature, event: str, **ctx: Any) -> bool:
    """Un cacciatore di taglie (`service.py`) cerca il suo ricercato: se la taglia non c'e' piu' o il ricercato non e' in gioco
    se ne va (o aspetta); in una stanza dove non si combatte (`PEACEFUL`) aspetta, altrimenti lo attacca o fa un passo verso di lui."""
    from pachimud.command.movement import move  # in funzione: rompe un ciclo di import

    name = getattr(mob, "ext", {}).get("bounty_target")
    if event != "pulse" or name is None or mob.srv is None:
        return False
    target = next((c for c in combat.everyone(mob.srv) if isinstance(c, Character) and c.name == name and c.room is not None), None)
    if target is not None and not bounty.has_entry(mob, target):
        vanish(mob)  # la taglia e' stata pagata o tolta
        return True
    if target is None or target.room.is_void or "PEACEFUL" in {f.upper() for f in target.room.flags}:
        return False
    if target.room is mob.room:
        mob.room.echo("spec.cacciatore_di_taglie.room", exclude=[mob], actor=mob, player=mob.name, target=target.name)
        combat.hit(mob, target)
        return True
    way = find_path(mob.room, lambda r: r is target.room, bounty.SEARCH_DEPTH)
    if way is None:
        return False
    here = mob.room
    move(mob, way.name.lower())
    return mob.room is not here


@room_special("guarnigione")
def guarnigione(room: Any, event: str, **ctx: Any) -> bool:
    """La guarnigione: marca la stanza dove si paga il riscatto (`ransom`) e si chiede dei cacciatori (`hunters`); non fa altro."""
    return False
