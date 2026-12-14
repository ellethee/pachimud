"""Capacita' di trasporto di una creatura, come `can_carry_w`/`can_carry_n` di ROM (`handler.c`)."""

from pachimud.object.enums import ObjectWearPosition

# Colonna `carry` di `str_app` di ROM (merc.h/const.c), indicizzata per forza 0-25; in decimi di libbra
# dopo la moltiplicazione per 10. Una forza oltre 25 vale come 25 (`can_carry_weight`). Uguale per tutte le razze e classi.
STR_CARRY = (
    0, 3, 3, 10, 25, 55, 80, 90, 100, 100, 115, 115, 130,
    130, 140, 150, 165, 180, 200, 225, 250, 300, 350, 400, 450, 500,
)  # fmt: skip

MAX_WEAR = len(ObjectWearPosition) - 1
"""Numero di slot di equipaggiamento: la base di `can_carry_number`. `LOADED` (il proiettile incoccato) non conta: la capienza
resta quella di prima che esistesse."""


def can_carry_weight(strength: int, level: int) -> int:
    """Peso massimo trasportabile (stessa unita' di `Object.weight`): `carry[STR] * 10 + livello * 25`.

    Una forza a 0 (non impostata) non contribuisce: resta solo il termine del livello."""
    strength = max(0, min(strength, len(STR_CARRY) - 1))
    return STR_CARRY[strength] * 10 + level * 25


def can_carry_number(dexterity: int, level: int) -> int:
    """Numero massimo di oggetti trasportabili: `MAX_WEAR + 2 * DEX + livello`.

    Una destrezza a 0 (non impostata) non contribuisce."""
    return MAX_WEAR + 2 * max(0, dexterity) + level
