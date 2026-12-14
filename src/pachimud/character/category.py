"""La categoria di un personaggio dalla media dei suoi livelli (le stesse di `who`): novizi, campioni, medi, esperti, adepti."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

CATEGORIES = ((11, "newbie"), (21, "chump"), (31, "medium"), (41, "expert"))
"""Limite (escluso) della media dei livelli -> categoria; oltre l'ultimo e' `adept`."""


def average_level(ch: Creature) -> int:
    """La media dei livelli del personaggio nelle sue classi (il livello, se non ne ha)."""
    levels = getattr(ch, "levels", None) or {}
    return sum(levels.values()) // max(1, len(levels)) if levels else ch.level


def category(ch: Creature) -> str:
    """La categoria del personaggio dalla media dei suoi livelli."""
    avg = average_level(ch)
    return next((name for limit, name in CATEGORIES if avg < limit), "adept")
