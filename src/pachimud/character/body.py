"""Corpo e capacita' derivate dalle statistiche: altezza/peso per taglia, bonus di forza (come `str_app` di ROM),
eta' dal tempo giocato."""

import random

from pachimud.character.race.enums import SizeType
from pachimud.config.balance import balance
from pachimud.weather.calendar import calendar


def random_body(size: SizeType, rng: random.Random | None = None) -> tuple[int, int]:
    """Altezza (cm) e peso (kg) a caso, attorno alla media della taglia (entro `body_spread`)."""
    rng = rng or random.Random()
    body = balance.character.body_by_size[size.name]
    spread = balance.character.body_spread
    return round(body.height * rng.uniform(1 - spread, 1 + spread)), round(body.weight * rng.uniform(1 - spread, 1 + spread))


def age_years(played_seconds: int) -> int:
    """Eta' in anni: parte da `balance.character.start_age` e cresce con il tempo giocato."""
    return balance.character.start_age + played_seconds // calendar.secs_per_year


def age_months(played_seconds: int) -> int:
    """Eta' in mesi: parte da `balance.character.start_age` e cresce con il tempo giocato."""
    return (balance.character.start_age * 12) + (played_seconds // (calendar.secs_per_year // 12))


def tier(value: int, limits: tuple[int, int, int, int]) -> str:
    """Giudizio (`awful`..`great`) di `value` rispetto a quattro soglie crescenti: sotto la prima `awful`, ecc."""
    names = ("awful", "poor", "average", "good", "great")
    return names[sum(value >= limit for limit in limits)]
