"""L'ora di gioco, calcolata dall'orologio reale."""

from dataclasses import dataclass

HOURS_PER_DAY = 24
DAYS_PER_MONTH = 35
MONTHS_PER_YEAR = 17


@dataclass(frozen=True, slots=True)
class GameTime:
    """Ora, giorno (0-34), mese (0-16) e anno del mondo."""

    hours: int
    day: int
    month: int
    year: int

    @property
    def weekday(self) -> int:
        """Giorno della settimana (0-6)."""
        return (DAYS_PER_MONTH * self.month + self.day + 1) % 7


def mud_time_passed(now: float, epoch: int, secs_per_hour: int = 75) -> GameTime:
    """Il tempo di gioco trascorso da `epoch` (secondi reali) a `now`.

    shortcut: un `now` prima di `epoch` vale come `epoch` senza anni negativi; servirebbe solo
    con un'epoca nel futuro."""
    secs = max(0, int(now) - epoch)
    day_secs = HOURS_PER_DAY * secs_per_hour
    month_secs = DAYS_PER_MONTH * day_secs
    year_secs = MONTHS_PER_YEAR * month_secs
    year, rest = divmod(secs, year_secs)
    month, rest = divmod(rest, month_secs)
    day, rest = divmod(rest, day_secs)
    return GameTime(hours=rest // secs_per_hour, day=day, month=month, year=year)
