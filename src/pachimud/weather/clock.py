"""L'ora di gioco, calcolata dall'orologio reale."""

from dataclasses import dataclass

from .calendar import calendar


@dataclass(frozen=True, slots=True)
class GameTime:
    """Ora, giorno, mese e anno del mondo (i giorni e i mesi contano da 0)."""

    hours: int
    day: int
    month: int
    year: int

    @property
    def weekday(self) -> int:
        """Giorno della settimana (0 a `days_per_week` - 1)."""
        return (calendar.days_per_month * self.month + self.day + 1) % calendar.days_per_week


def mud_time_passed(now: float, epoch: int, secs_per_hour: int = 75) -> GameTime:
    """Il tempo di gioco trascorso da `epoch` (secondi reali) a `now`.

    shortcut: un `now` prima di `epoch` vale come `epoch` senza anni negativi; servirebbe solo
    con un'epoca nel futuro."""
    secs = max(0, int(now) - epoch)
    day_secs = calendar.hours_per_day * secs_per_hour
    month_secs = calendar.days_per_month * day_secs
    year_secs = calendar.months_per_year * month_secs
    year, rest = divmod(secs, year_secs)
    month, rest = divmod(rest, month_secs)
    day, rest = divmod(rest, day_secs)
    return GameTime(hours=rest // secs_per_hour, day=day, month=month, year=year)
