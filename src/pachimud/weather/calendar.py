"""Il calendario del mondo: i valori stanno in `definitions/tables/calendar.yaml`, qui ci sono nomi, tipi e controlli.

Un mondo lo cambia con un suo `definitions/tables/calendar.yaml` che contiene solo le sezioni da cambiare (una lista si sostituisce
intera, una mappa si fonde voce per voce: regola di `config/tables.py`). `calendar` e' l'istanza in vigore, aggiornata sul posto a ogni
`apply_tables`. Chi cambia il numero di mesi o di giorni della settimana deve fornire anche i testi `weather.months.N`,
`weather.month.N` e `weather.weekdays.N` dei cataloghi di traduzione (`pachimud validate` li cerca)."""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.config.tables import settings


class MonthSpan(BaseModel):
    """Un intervallo di mesi, estremi compresi (il primo mese dell'anno e' lo 0)."""

    model_config = ConfigDict(extra="forbid")

    first: int = Field(ge=0)
    last: int = Field(ge=0)

    def contains(self, month: int) -> bool:
        """Il mese e' dentro l'intervallo."""
        return self.first <= month <= self.last


class Daylight(MonthSpan):
    """Alba e tramonto (ore) per i mesi dell'intervallo."""

    sun_rise: int = Field(ge=0)
    sun_set: int = Field(ge=1)


class Season(BaseModel):
    """Un cambio di stagione: dal mese `month` si emette l'evento `signal` (`spring`, `summer`, `fall` o `winter`)."""

    model_config = ConfigDict(extra="forbid")

    month: int = Field(ge=0)
    signal: str


class MoonPhase(BaseModel):
    """Una fase della luna: vale per i giorni del ciclo prima di `below` (la prima che corrisponde; l'ultima prende il resto)."""

    model_config = ConfigDict(extra="forbid")

    below: int = Field(ge=1)
    phase: str
    """Il nome che entra nel messaggio `weather.moon_rise` (`{phase}`)."""


class Moon(BaseModel):
    """Il ciclo della luna e le ore in cui sorge, cala e fa luce."""

    model_config = ConfigDict(extra="forbid")

    cycle_days: int = Field(ge=1)
    """I giorni del ciclo (`moontype` va da 1 a questo numero)."""
    rise_hour: int = Field(ge=0)
    set_hour: int = Field(ge=0)
    noon_hour: int = Field(ge=0)
    """L'ora del messaggio di mezzogiorno."""
    phases: list[MoonPhase] = Field(min_length=1)
    bright: MonthSpan
    """I giorni del ciclo (qui `first`-`last` sono giorni) in cui al sorgere la luna fa un grado di luce in piu'."""
    dark_at_set: MonthSpan
    """I giorni del ciclo in cui, calando, la luna lascia il buio."""

    def phase(self, day: int) -> str:
        """Il nome della fase per il giorno del ciclo."""
        return next((p.phase for p in self.phases if day < p.below), self.phases[-1].phase)


class Pressure(BaseModel):
    """La pressione e le soglie con cui cambia il cielo (sereno, nuvoloso, pioggia, temporale)."""

    model_config = ConfigDict(extra="forbid")

    min: int
    max: int
    max_change: int = Field(ge=0)
    """Quanto puo' cambiare la pressione in un'ora."""
    start_base: int
    start_calm_dice: int = Field(ge=1)
    start_other_dice: int = Field(ge=1)
    """All'avvio la pressione e' `start_base` piu' 1d`start_calm_dice` (mesi calmi) o 1d`start_other_dice`."""
    target_unstable: int
    target_stable: int
    """Verso cui tende la pressione: nei mesi `low_pressure_months` `target_unstable`, altrimenti `target_stable`."""
    maybe_one_in: int = Field(ge=1)
    """Le soglie `*_maybe` fanno cambiare il cielo una volta su tanto."""
    clear_to_cloudy: int
    clear_to_cloudy_maybe: int
    cloudy_to_rain: int
    cloudy_to_rain_maybe: int
    cloudy_to_clear: int
    rain_to_storm_maybe: int
    rain_to_cloudy: int
    rain_to_cloudy_maybe: int
    storm_to_cloudy: int
    storm_to_cloudy_maybe: int


class Night(BaseModel):
    """Le ore di buio con cui parte il server prima del primo cambio d'ora."""

    model_config = ConfigDict(extra="forbid")

    dark_until: int
    dark_from: int


SEASON_SIGNALS = ("spring", "summer", "fall", "winter")
"""Gli eventi di stagione che il motore conosce (`weather.events.EVENTS`)."""


class Calendar(BaseModel):
    """Il contenuto di `tables/calendar.yaml`."""

    model_config = ConfigDict(extra="forbid")

    hours_per_day: int = Field(ge=1)
    days_per_month: int = Field(ge=1)
    months_per_year: int = Field(ge=1)
    days_per_week: int = Field(ge=1)
    played_secs_per_hour: int = Field(ge=1)
    """Secondi di tempo giocato che valgono un'ora di gioco per l'eta' del personaggio (a prescindere da `secs_per_mud_hour`)."""
    month_messages: list[int]
    """I mesi che hanno una frase (`weather.month.N`) quando cominciano."""
    seasons: list[Season]
    """I mesi in cui comincia una stagione."""
    daylight: list[Daylight] = Field(min_length=1)
    """Alba e tramonto per mese: ogni mese dell'anno in uno e un solo intervallo."""
    warm_months: MonthSpan
    """I mesi in cui la pioggia e' pioggia e non neve."""
    low_pressure_months: MonthSpan
    """I mesi in cui la pressione tende a 985 invece che a 1015 (cielo piu' instabile)."""
    calm_start_months: MonthSpan
    """I mesi in cui all'avvio la pressione sale poco (`pressure.start_calm_dice`)."""
    moon: Moon
    pressure: Pressure
    night: Night
    """Fino a quest'ora (compresa) e da quest'ora in poi il server che parte vede il buio."""

    @model_validator(mode="after")
    def _coherent(self) -> "Calendar":
        """Mesi dentro l'anno, stagioni note, alba e tramonto dentro il giorno e coperti tutti i mesi."""
        months = range(self.months_per_year)
        problems = [f"month_messages: il mese {m} non esiste" for m in self.month_messages if m not in months]
        problems += [f"seasons: il mese {s.month} non esiste" for s in self.seasons if s.month not in months]
        problems += [f"seasons: '{s.signal}' non e' una stagione ({', '.join(SEASON_SIGNALS)})" for s in self.seasons if s.signal not in SEASON_SIGNALS]
        for name in ("warm_months", "low_pressure_months", "calm_start_months"):
            span: MonthSpan = getattr(self, name)
            if span.first > span.last or span.last not in months:
                problems.append(f"{name}: {span.first}-{span.last} non sta nell'anno (0-{self.months_per_year - 1})")
        problems += self._daylight_problems(months) + self._moon_problems()
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def _daylight_problems(self, months: range) -> list[str]:
        """Intervalli di luce fuori dall'anno, alba e tramonto fuori dal giorno, mesi scoperti o doppi."""
        problems: list[str] = []
        for d in self.daylight:
            if d.first > d.last or d.last not in months:
                problems.append(f"daylight: {d.first}-{d.last} non sta nell'anno (0-{self.months_per_year - 1})")
            if not d.sun_rise < d.sun_set <= self.hours_per_day:
                problems.append(f"daylight: {d.first}-{d.last}: serve sun_rise < sun_set <= {self.hours_per_day}")
        problems += [f"daylight: il mese {m} e' in {n} intervalli (ne serve uno)" for m in months if (n := sum(d.contains(m) for d in self.daylight)) != 1]
        return problems

    def _moon_problems(self) -> list[str]:
        """Ore della luna fuori dal giorno, giorni di luce o di buio fuori dal ciclo."""
        moon = self.moon
        problems = []
        if any(h >= self.hours_per_day for h in (moon.rise_hour, moon.set_hour, moon.noon_hour)):
            problems.append("moon: le ore devono stare nel giorno")
        if any(not 0 < sp.first <= sp.last <= moon.cycle_days for sp in (moon.bright, moon.dark_at_set)):
            problems.append("moon: bright e dark_at_set devono stare nel ciclo")
        return problems

    @property
    def secs_per_year(self) -> int:
        """Secondi di tempo giocato che valgono un anno di eta'."""
        return self.hours_per_day * self.days_per_month * self.months_per_year * self.played_secs_per_hour

    def sun_hours(self, month: int) -> tuple[int, int]:
        """Alba e tramonto del mese."""
        d = next(d for d in self.daylight if d.contains(month))
        return d.sun_rise, d.sun_set

    def season_signal(self, month: int) -> str | None:
        """L'evento di stagione che comincia con questo mese, se c'e'."""
        return next((s.signal for s in self.seasons if s.month == month), None)


calendar = settings("calendar", Calendar, PACKAGED_DEFINITIONS)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
