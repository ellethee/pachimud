"""Corpo e capacita' derivate dalle statistiche: altezza/peso per taglia, bonus di forza (come `str_app` di ROM),
eta' dal tempo giocato."""

import random

from pachimud.character.race.enums import SizeType

BODY_BY_SIZE: dict[SizeType, tuple[int, int]] = {
    SizeType.TINY: (30, 2),
    SizeType.SMALL: (120, 30),
    SizeType.MEDIUM: (175, 70),
    SizeType.LARGE: (230, 150),
    SizeType.HUGE: (350, 400),
    SizeType.GIANT: (500, 900),
}
"""Altezza (cm) e peso (kg) medi per taglia."""

# (tohit, todam) di `str_app` di ROM, per forza 0-25
STR_BONUS = (
    (-5, -4), (-5, -4), (-3, -2), (-3, -1), (-2, -1), (-2, -1), (-1, 0), (-1, 0), (0, 0), (0, 0),
    (0, 0), (0, 0), (0, 0), (0, 0), (0, 1), (1, 1), (1, 2), (2, 3), (2, 3), (3, 5),
    (3, 6), (4, 7), (4, 8), (5, 9), (6, 10), (7, 11),
)  # fmt: skip

START_AGE = 17
SECS_PER_YEAR = 24 * 35 * 17 * 60
"""Un anno di gioco: 17 mesi da 35 giorni da 24 ore, con l'ora di gioco di un minuto (come ROM)."""


def random_body(size: SizeType, rng: random.Random | None = None) -> tuple[int, int]:
    """Altezza (cm) e peso (kg) a caso, attorno alla media della taglia (+-10%)."""
    rng = rng or random.Random()
    height, weight = BODY_BY_SIZE[size]
    return round(height * rng.uniform(0.9, 1.1)), round(weight * rng.uniform(0.9, 1.1))


def hit_damage_bonus(strength: int) -> tuple[int, int]:
    """Bonus a colpire e al danno dalla forza; una forza fuori scala vale come il limite piu' vicino."""
    return STR_BONUS[max(0, min(strength, len(STR_BONUS) - 1))]


def age_years(played_seconds: int) -> int:
    """Eta' in anni: parte da `START_AGE` e cresce con il tempo giocato."""
    return START_AGE + played_seconds // SECS_PER_YEAR


def age_months(played_seconds: int) -> int:
    """Eta' in mesi: parte da `START_AGE` e cresce con il tempo giocato."""
    return (START_AGE * 12) + (played_seconds // (SECS_PER_YEAR // 12))


def tier(value: int, limits: tuple[int, int, int, int]) -> str:
    """Giudizio (`awful`..`great`) di `value` rispetto a quattro soglie crescenti: sotto la prima `awful`, ecc."""
    names = ("awful", "poor", "average", "good", "great")
    return names[sum(value >= limit for limit in limits)]
