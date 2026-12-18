"""Corpo e capacita' derivate dalle statistiche: altezza/peso per taglia, bonus di forza (come `str_app` di ROM),
eta' dal tempo giocato."""

import random

from pachimud.character.race.enums import SizeType
from pachimud.config.balance import balance

BODY_BY_SIZE: dict[SizeType, tuple[int, int]] = {
    SizeType.TINY: (30, 2),
    SizeType.SMALL: (120, 30),
    SizeType.MEDIUM: (175, 70),
    SizeType.LARGE: (230, 150),
    SizeType.HUGE: (350, 400),
    SizeType.GIANT: (500, 900),
}
"""Altezza (cm) e peso (kg) medi per taglia."""

SECS_PER_YEAR = 24 * 35 * 17 * 60
"""Un anno di gioco: 17 mesi da 35 giorni da 24 ore, con l'ora di gioco di un minuto (come ROM)."""


def random_body(size: SizeType, rng: random.Random | None = None) -> tuple[int, int]:
    """Altezza (cm) e peso (kg) a caso, attorno alla media della taglia (+-10%)."""
    rng = rng or random.Random()
    height, weight = BODY_BY_SIZE[size]
    return round(height * rng.uniform(0.9, 1.1)), round(weight * rng.uniform(0.9, 1.1))


def age_years(played_seconds: int) -> int:
    """Eta' in anni: parte da `balance.character.start_age` e cresce con il tempo giocato."""
    return balance.character.start_age + played_seconds // SECS_PER_YEAR


def age_months(played_seconds: int) -> int:
    """Eta' in mesi: parte da `balance.character.start_age` e cresce con il tempo giocato."""
    return (balance.character.start_age * 12) + (played_seconds // (SECS_PER_YEAR // 12))


def tier(value: int, limits: tuple[int, int, int, int]) -> str:
    """Giudizio (`awful`..`great`) di `value` rispetto a quattro soglie crescenti: sotto la prima `awful`, ecc."""
    names = ("awful", "poor", "average", "good", "great")
    return names[sum(value >= limit for limit in limits)]
