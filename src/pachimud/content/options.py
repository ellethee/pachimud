"""Le opzioni di `pachimud validate`: soglie del lint di stile e codici da ignorare (sezione `validate:` di `pachimud.yaml`)."""

from __future__ import annotations

from pydantic import BaseModel, Field

TIME_WORDS = (
    "giorno", "notte", "alba", "tramonto", "pioggia", "piove", "piovere", "pioggerella", "neve", "nevica", "nevicata", "temporale",
    "daylight", "night", "nighttime", "dawn", "sunset", "sunrise", "rain", "raining", "snow", "snowing", "storm",
)  # fmt: skip
"""Le parole che legano una descrizione a un'ora o al meteo: una stanza non cambia col tempo."""


class StyleOptions(BaseModel):
    """Le soglie del lint di stile ."""

    enabled: bool = True
    """`False` spegne tutto il lint di stile (i codici `style-*`)."""
    room_name_max: int = Field(default=80, gt=0)
    """Lunghezza massima del titolo di una stanza."""
    description_min_lines: int = Field(default=3, ge=0)
    description_max_lines: int = Field(default=8, gt=0)
    description_width: int = Field(default=80, gt=0)
    """Colonne massime di una riga della descrizione (una riga piu' lunga conta come piu' righe)."""
    short_max: int = Field(default=40, gt=0)
    """Lunghezza massima della descrizione corta di mob e oggetti."""
    long_max: int = Field(default=80, gt=0)
    """Lunghezza massima della descrizione lunga di mob e oggetti."""
    time_words: list[str] = Field(default_factory=lambda: list(TIME_WORDS))
    """Le parole proibite nelle descrizioni delle stanze (minuscole, parola intera)."""


class ValidateOptions(BaseModel):
    """La sezione `validate:` della configurazione."""

    ignore: list[str] = []
    """I codici di problema da non riportare (per esempio `exit-one-way`)."""
    known_keys: list[str] = []
    """Chiavi YAML in piu' che i pacchetti di estensione leggono: non danno l'avviso `unknown-key`."""
    style: StyleOptions = Field(default_factory=StyleOptions)
