"""Meteo e luce globale: le ore che passano, il tempo che cambia e la luce."""

from __future__ import annotations

from dataclasses import dataclass, field
from random import randint

from .clock import GameTime

SKY_CLOUDLESS, SKY_CLOUDY, SKY_RAINING, SKY_LIGHTNING = range(4)
MONTH_MESSAGES = (0, 1, 2, 3, 4, 8, 12, 13, 14, 15, 16)
"""I mesi che hanno una frase quando cominciano."""
GOOD_SEASON = range(4, 14)
"""Mesi (4-13) in cui la pioggia e' pioggia e non neve."""


SEASON_SIGNALS = {4: "spring", 8: "summer", 12: "fall", 16: "winter"}
"""Primavera, estate, autunno e inverno."""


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

    pressure: int = 960
    change: int = 0
    sky: int = SKY_CLOUDLESS
    light_level: int = 4
    moontype: int = 1
    sun_rise: int = 5
    sun_set: int = 18
    moon_rise: int = 22
    moon_set: int = 3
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
        w.light_level = 0 if now.hours <= 4 or now.hours >= 21 else 4
        w.pressure = 960 + (dice(1, 50) if 7 <= now.month <= 12 else dice(1, 80))
        return w

    def set_eclipse(self, on: bool) -> None:
        """`interven eclipse`: con l'eclissi la luce globale va a zero (`switch_light(SUN_DARK)`); senza, la luce torna
        al prossimo sorgere del sole."""
        self.eclipse = on
        if on:
            self.light_level = 0

    def season(self, month: int) -> None:
        """Cambio di stagione: alba e tramonto dipendono dal mese."""
        if month <= 3 or month == 16:
            self.sun_rise, self.sun_set = 9, 16
        elif month <= 7 or 12 <= month <= 15:
            self.sun_rise, self.sun_set = 7, 18
        else:
            self.sun_rise, self.sun_set = 5, 20

    def update(self, now: GameTime) -> list[Event]:
        """Avanza ora per ora fino a `now` (anche piu' ore se il server era fermo o lento): per ogni ora gli eventi di
        sole e luna e il cambio di tempo. Ritorna i messaggi da mandare a chi e' all'aperto."""
        events: list[Event] = []
        for _ in range(24):
            if self.hour == now.hours:
                break
            self.hour = (self.hour + 1) % 24
            if self.hour == 0:
                self.moontype = self.moontype + 1 if self.moontype < 32 else 1
                self.day += 1
                if self.day in (6, 13, 20, 27, 34):
                    self.signals.append("week")
                if self.day > 34:
                    self.day, self.month = 0, (self.month + 1) % 17
                    if self.month in MONTH_MESSAGES:
                        events.append(Event(f"weather.month.{self.month}"))
                    self.signals.append("month")
                    if self.month in SEASON_SIGNALS:
                        self.signals.append(SEASON_SIGNALS[self.month])
                self.season(self.month)
            events += self._hour_events(self.hour)
            events += self._weather_change()
        self.day, self.month = now.day, now.month
        return events

    def _hour_events(self, hour: int) -> list[Event]:
        """`another_hour`: alba, tramonto, luna e mezzogiorno."""
        events: list[Event] = []
        if hour == self.moon_rise:
            phase = "new" if self.moontype < 4 else "waxing" if self.moontype < 12 else "full" if self.moontype < 20 else "waning" if self.moontype < 28 else "new"
            self.light_level = 1  # `switch_light(MOON_RISE)`
            events.append(Event("weather.moon_rise", params={"phase": phase}))
            if 16 < self.moontype < 22:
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
        if hour == self.moon_set:
            if 15 < self.moontype < 25:
                self.light_level = 0
                events.append(Event("weather.moon_set_dark"))
            else:
                events.append(Event("weather.moon_set"))
        if hour == 12:
            events.append(Event("weather.noon"))
        return events

    def _weather_change(self) -> list[Event]:
        """La pressione cambia e con lei il cielo."""
        month = self.month
        diff = (-2 if self.pressure > 985 else 2) if 9 <= month <= 16 else (-2 if self.pressure > 1015 else 2)
        self.change = max(-12, min(12, self.change + dice(1, 4) * diff + dice(2, 6) - dice(2, 6)))
        self.pressure = max(960, min(1040, self.pressure + self.change))
        p, change = self.pressure, 0
        if self.sky == SKY_CLOUDLESS:
            change = 1 if p < 990 or (p < 1010 and dice(1, 4) == 1) else 0
        elif self.sky == SKY_CLOUDY:
            if p < 970:
                change = 2
            elif p < 990:
                change = 2 if dice(1, 4) == 1 else 0
            elif p > 1030 and dice(1, 4) == 1:
                change = 3
        elif self.sky == SKY_RAINING:
            if p < 970:
                change = 4 if dice(1, 4) == 1 else 0
            elif p > 1030:
                change = 5
            elif p > 1010 and dice(1, 4) == 1:
                change = 5
        elif self.sky == SKY_LIGHTNING:
            if p > 1010 or (p > 990 and dice(1, 4) == 1):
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
        season = "warm" if self.month in GOOD_SEASON else "cold"
        return [Event(f"weather.sky.{change}.{season}.{scope}", scope) for scope in ("desert", "arctic", "other")]


_current: Weather | None = None


def get_weather() -> Weather | None:
    """Il meteo del server in corso (`None` finche' non parte: la luce globale vale allora come giorno)."""
    return _current


def set_weather(weather: Weather | None) -> None:
    """Imposta il meteo globale (lo fa il server all'avvio)."""
    global _current
    _current = weather
