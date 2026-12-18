"""Meteo e luce globale: le ore che passano, il tempo che cambia e la luce."""

from __future__ import annotations

from dataclasses import dataclass, field
from random import randint

from .calendar import calendar
from .clock import GameTime

SKY_CLOUDLESS, SKY_CLOUDY, SKY_RAINING, SKY_LIGHTNING = range(4)


@dataclass(frozen=True, slots=True)
class Event:
    """Un messaggio per chi e' all'aperto: `scope` e' `outdoor` (tutti), `desert`, `arctic` o `other` (clima temperato)."""

    key: str
    scope: str = "outdoor"
    params: dict[str, str] = field(default_factory=dict)


def dice(n: int, size: int) -> int:
    """Somma di `n` dadi a `size` facce."""
    return sum(randint(1, size) for _ in range(n))


@dataclass(slots=True)
class Weather:
    """Lo stato del cielo, la pressione e il livello di luce globale (0 buio, 4 giorno)."""

    pressure: int = field(default_factory=lambda: calendar.pressure.start_base)
    change: int = 0
    sky: int = SKY_CLOUDLESS
    light_level: int = 4
    moontype: int = 1
    sun_rise: int = field(default_factory=lambda: calendar.sun_hours(0)[0])
    sun_set: int = field(default_factory=lambda: calendar.sun_hours(0)[1])
    hour: int = 0
    day: int = 0
    month: int = 0
    eclipse: bool = False
    """Il mondo resta al buio, il sole non sorge."""
    signals: list[str] = field(default_factory=list)
    """Eventi del calendario (`week`, `month`, `spring`, `summer`, `fall`, `winter`) non ancora consegnati: il server li
    passa a `weather.events.emit`."""

    @classmethod
    def start(cls, now: GameTime) -> Weather:
        """Lo stato all'avvio: luna dal giorno, luce dall'ora, pressione dalla stagione."""
        w = cls(moontype=now.day or 1, hour=now.hours, day=now.day, month=now.month)
        w.season(now.month)
        w.light_level = 0 if now.hours <= calendar.night.dark_until or now.hours >= calendar.night.dark_from else 4
        p = calendar.pressure
        w.pressure = p.start_base + dice(1, p.start_calm_dice if calendar.calm_start_months.contains(now.month) else p.start_other_dice)
        return w

    def set_eclipse(self, on: bool) -> None:
        """`interven eclipse`: con l'eclissi la luce globale va a zero (`switch_light(SUN_DARK)`); senza, la luce torna
        al prossimo sorgere del sole."""
        self.eclipse = on
        if on:
            self.light_level = 0

    def season(self, month: int) -> None:
        """Cambio di stagione: alba e tramonto dipendono dal mese."""
        self.sun_rise, self.sun_set = calendar.sun_hours(month)

    def update(self, now: GameTime) -> list[Event]:
        """Avanza ora per ora fino a `now` (anche piu' ore se il server era fermo o lento): per ogni ora gli eventi di
        sole e luna e il cambio di tempo. Ritorna i messaggi da mandare a chi e' all'aperto."""
        events: list[Event] = []
        for _ in range(calendar.hours_per_day):
            if self.hour == now.hours:
                break
            self.hour = (self.hour + 1) % calendar.hours_per_day
            if self.hour == 0:
                self.moontype = self.moontype + 1 if self.moontype < calendar.moon.cycle_days else 1
                self.day += 1
                if self.day < calendar.days_per_month and (self.day + 1) % calendar.days_per_week == 0:
                    self.signals.append("week")
                if self.day >= calendar.days_per_month:
                    self.day, self.month = 0, (self.month + 1) % calendar.months_per_year
                    if self.month in calendar.month_messages:
                        events.append(Event(f"weather.month.{self.month}"))
                    self.signals.append("month")
                    if signal := calendar.season_signal(self.month):
                        self.signals.append(signal)
                self.season(self.month)
            events += self._hour_events(self.hour)
            events += self._weather_change()
        self.day, self.month = now.day, now.month
        return events

    def _hour_events(self, hour: int) -> list[Event]:
        """`another_hour`: alba, tramonto, luna e mezzogiorno."""
        events: list[Event] = []
        moon = calendar.moon
        if hour == moon.rise_hour:
            self.light_level = 1  # `switch_light(MOON_RISE)`
            events.append(Event("weather.moon_rise", params={"phase": moon.phase(self.moontype)}))
            if moon.bright.contains(self.moontype):
                self.light_level += 1  # luna quasi piena: piu' luce
        if hour == self.sun_rise and not self.eclipse:
            events.append(Event("weather.sun_rise"))
        if hour == self.sun_rise + 1 and not self.eclipse:
            self.light_level = 4
            events.append(Event("weather.day"))
        if hour == self.sun_set and not self.eclipse:
            events.append(Event("weather.sun_set"))
        if hour == self.sun_set + 1:
            self.light_level = 0
            events.append(Event("weather.night"))
        if hour == moon.set_hour:
            if moon.dark_at_set.contains(self.moontype):
                self.light_level = 0
                events.append(Event("weather.moon_set_dark"))
            else:
                events.append(Event("weather.moon_set"))
        if hour == moon.noon_hour:
            events.append(Event("weather.noon"))
        return events

    def _weather_change(self) -> list[Event]:
        """La pressione cambia e con lei il cielo."""
        t = calendar.pressure
        target = t.target_unstable if calendar.low_pressure_months.contains(self.month) else t.target_stable
        diff = -2 if self.pressure > target else 2
        self.change = max(-t.max_change, min(t.max_change, self.change + dice(1, 4) * diff + dice(2, 6) - dice(2, 6)))
        self.pressure = max(t.min, min(t.max, self.pressure + self.change))
        p, change = self.pressure, 0

        def maybe() -> bool:
            """Una volta ogni `maybe_one_in`."""
            return dice(1, t.maybe_one_in) == 1

        if self.sky == SKY_CLOUDLESS:
            change = 1 if p < t.clear_to_cloudy or (p < t.clear_to_cloudy_maybe and maybe()) else 0
        elif self.sky == SKY_CLOUDY:
            if p < t.cloudy_to_rain:
                change = 2
            elif p < t.cloudy_to_rain_maybe:
                change = 2 if maybe() else 0
            elif p > t.cloudy_to_clear and maybe():
                change = 3
        elif self.sky == SKY_RAINING:
            if p < t.rain_to_storm_maybe:
                change = 4 if maybe() else 0
            elif p > t.rain_to_cloudy:
                change = 5
            elif p > t.rain_to_cloudy_maybe and maybe():
                change = 5
        elif self.sky == SKY_LIGHTNING:
            if p > t.storm_to_cloudy or (p > t.storm_to_cloudy_maybe and maybe()):
                change = 6
        else:
            self.sky = SKY_CLOUDLESS
        return self.change_weather(change)

    def change_weather(self, change: int) -> list[Event]:
        """Cambia il cielo e dice cosa succede (diverso nel deserto, al polo e altrove, e per stagione)."""
        if change <= 0:
            return []
        if change == 1:
            self.sky = SKY_CLOUDY
            return [Event("weather.sky.1")]
        if change == 3:
            self.sky = SKY_CLOUDLESS
            return [Event("weather.sky.3")]
        self.sky = {2: SKY_RAINING, 4: SKY_LIGHTNING, 5: SKY_CLOUDY}.get(change, SKY_RAINING)
        season = "warm" if calendar.warm_months.contains(self.month) else "cold"
        return [Event(f"weather.sky.{change}.{season}.{scope}", scope) for scope in ("desert", "arctic", "other")]


_current: Weather | None = None


def get_weather() -> Weather | None:
    """Il meteo del server in corso (`None` finche' non parte: la luce globale vale allora come giorno)."""
    return _current


def set_weather(weather: Weather | None) -> None:
    """Imposta il meteo globale (lo fa il server all'avvio)."""
    global _current
    _current = weather
