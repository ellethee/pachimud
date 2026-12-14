"""`time` e `weather`."""

from pachimud.character.creature import Creature
from pachimud.weather import get_weather
from pachimud.zone.room.room import is_outside


from .registry import command

GROUP = "explore"
GROUP_DESCRIPTION = "Esplorazione"


def _clock_key(hours: int) -> tuple[str, dict[str, int]]:
    """Chiave e parametri della frase sull'ora (mezzanotte, l'una, di notte, della mattina...)."""
    if hours in (0, 24):
        return "midnight", {}
    if hours == 1:
        return "one_night", {}
    if 2 <= hours <= 4:
        return "night", {"hour": hours}
    if 5 <= hours <= 11:
        return "morning", {"hour": hours}
    if hours == 12:
        return "noon", {}
    if hours == 13:
        return "one", {}
    if 14 <= hours <= 18:
        return "afternoon", {"hour": hours % 12}
    return "evening", {"hour": hours % 12}


@command("time")
def time_cmd(character: Creature, *_: str) -> None:
    """Dice che ora e che giorno e' nel mondo."""
    now = character.srv.game_time()  # type: ignore[attr-defined]
    key, params = _clock_key(now.hours)
    ch = character
    lines = [
        ch.t(f"commands.explore.time.clock.{key}", **params) + ch.t(f"weather.weekdays.{now.weekday}"),
        ch.t("commands.explore.time.date", day=now.day + 1, month=ch.t(f"weather.months.{now.month}"), year=now.year),
    ]
    ch.tell(*lines)


@command("weather")
def weather_cmd(character: Creature, *_: str) -> None:
    """Dice che tempo fa fuori (solo se sei all'aperto)."""
    ch, weather = character, get_weather()
    if weather is None or not is_outside(ch.room):
        ch.message(ch.t("commands.explore.weather.errors.indoors"))
        return
    wind = "warm" if weather.change >= 0 else "rheumatism"
    ch.message(ch.t("commands.explore.weather.sky", sky=ch.t(f"commands.explore.weather.skies.{weather.sky}"),
                    wind=ch.t(f"commands.explore.weather.wind.{wind}")))
