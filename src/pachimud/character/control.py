"""Controllo di un mob da parte di un immortale: il giocatore resta lo stesso, i comandi
che scrive e i messaggi che riceve passano al mob finche' non lo lascia."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pachimud.character.creature import Creature


def take_control(player: Any, mob: Creature) -> None:
    """`switch`: `player` comanda `mob` (il suo personaggio resta dov'e')."""
    player.puppet = mob
    mob.player = player
    player.character.player = None  # il corpo dell'immortale resta inerte: niente messaggi finche' e' via


def release_control(creature: Creature) -> bool:
    """`return`: `creature` torna senza giocatore. Ritorna `False` se non era comandata da nessuno."""
    player = getattr(creature, "player", None)
    if player is None or getattr(player, "puppet", None) is not creature:
        return False
    player.puppet = None
    creature.player = None  # type: ignore[assignment]
    if player.character.player is None:
        player.character.player = player
    return True
