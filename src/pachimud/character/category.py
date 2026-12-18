"""La categoria di un personaggio dalla media dei suoi livelli (le stesse di `who`): novizi, campioni, medi, esperti, adepti."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.config.balance import balance

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

def average_level(ch: Creature) -> int:
    """La media dei livelli del personaggio nelle sue classi (il livello, se non ne ha)."""
    levels = getattr(ch, "levels", None) or {}
    return sum(levels.values()) // max(1, len(levels)) if levels else ch.level


def category(ch: Creature) -> str:
    """La categoria del personaggio dalla media dei suoi livelli."""
    avg = average_level(ch)
    return next((c.name for c in balance.character.categories if avg < c.below), balance.character.category_beyond)
