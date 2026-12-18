"""Capacita' di trasporto di una creatura, come `can_carry_w`/`can_carry_n` di ROM (`handler.c`)."""

from pachimud.config.balance import balance
from pachimud.object.enums import ObjectWearPosition

MAX_WEAR = len(ObjectWearPosition) - 1
"""Numero di slot di equipaggiamento: la base di `can_carry_number`. `LOADED` (il proiettile incoccato) non conta: la capienza
resta quella di prima che esistesse."""


def can_carry_weight(strength: int, level: int) -> int:
    """Peso massimo trasportabile (stessa unita' di `Object.weight`): `carry[STR] * 10 + livello * 25`.

    Una forza a 0 (non impostata) non contribuisce: resta solo il termine del livello."""
    return balance.carry(strength) * 10 + level * 25


def can_carry_number(dexterity: int, level: int) -> int:
    """Numero massimo di oggetti trasportabili: `MAX_WEAR + 2 * DEX + livello`.

    Una destrezza a 0 (non impostata) non contribuisce."""
    return MAX_WEAR + 2 * max(0, dexterity) + level
