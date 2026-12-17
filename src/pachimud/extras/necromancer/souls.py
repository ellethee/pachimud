"""Le anime del Necromante: si prelevano dai cadaveri, non si rigenerano con il riposo e si
spendono negli incantesimi di necromanzia (`spells.py`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.creature import is_player
from pachimud.api import ext_of
from pachimud.extras.necromancer.balance import balance

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

CLASS_ID = "necromancer"
"""shortcut: il massimo dovrebbe dipendere da caratteristiche, classe, livello e oggetti; per ora `balance.base_souls + livello // 2`
(AN 0/11 a livello 12 come nella schermata di p. 68), senza caratteristiche ne' oggetti, da rivedere se si sapra' di piu'."""


def souls_max(ch: Creature) -> int:
    """Il massimo di anime che `ch` puo' immagazzinare: 0 se non ha la classe Necromante."""
    level = ch.levels.get(CLASS_ID, 0) if hasattr(ch, "levels") else 0
    return balance.base_souls + level // 2 if level else 0


def souls_of(ch: Creature) -> int:
    """Le anime attualmente immagazzinate (0 per i mob)."""
    return state.souls if (state := ext_of(ch, "necromancer")) else 0


def gain_souls(ch: Creature, amount: int = 1) -> int:
    """Aggiunge fino a `amount` anime, senza superare il massimo; ritorna quante ne sono entrate davvero."""
    added = max(0, min(amount, souls_max(ch) - souls_of(ch)))
    if added and is_player(ch):
        ch.ext["necromancer"].souls = souls_of(ch) + added
    return added


def spend_souls(ch: Creature, amount: int) -> bool:
    """Spende `amount` anime se ci sono; altrimenti non tocca nulla e ritorna `False`."""
    if souls_of(ch) < amount:
        return False
    if is_player(ch):
        ch.ext["necromancer"].souls = souls_of(ch) - amount
    return True


def vitals(ch: Creature) -> dict[str, int]:
    """I campi `an`/`an_max` di `Char.Vitals` (client italiano): anime e massimo (0 per le altre classi)."""
    return {"an": souls_of(ch), "an_max": souls_max(ch)}
