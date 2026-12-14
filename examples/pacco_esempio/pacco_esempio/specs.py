"""Una spec_proc di mob in Python: il bardo del fiordo accoglie chi entra e rimette in sesto i feriti."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.api import heal, mob_special

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

HEAL = 10
"""Punti ferita ridati a chi entra ferito."""


@mob_special("bardo_del_fiordo")
def bardo_del_fiordo(mob: Creature, event: str, **ctx: Any) -> bool:
    """All'evento `enter` canta per il giocatore appena entrato (`who`) e, se e' ferito, lo cura di `HEAL` punti.
    Ignora gli altri eventi (ritorna `False`)."""
    who = ctx.get("who")
    if event != "enter" or who is None or who.is_mob:
        return False
    if heal(who, HEAL):
        who.message(who.t("pacco_esempio.bardo.cura", player=mob.name))
    mob.room.echo("pacco_esempio.bardo.saluto", exclude=[mob], actor=mob, player=mob.name, target=who.name)
    return True
