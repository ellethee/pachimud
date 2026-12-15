"""Il formato di `brew*.yaml`: le ricette di distillazione."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field


class Recipe(BaseModel):
    """Una ricetta: gli ingredienti (vnum di oggetti, uno per pezzo, anche ripetuti), il risultato e cio' che costa."""

    model_config = ConfigDict(extra="forbid")  # un campo sbagliato e' un errore di `validate`, non un valore ignorato in silenzio

    id: str = Field(pattern=re.compile(r"^\w+$").pattern)
    name: str
    ingredients: list[int] = Field(min_length=1)
    result: int
    level: int = Field(default=1, ge=1)
    """Livello minimo (il piu' alto fra le classi)."""
    mana: int = Field(default=0, ge=0)
    wait: int = Field(default=8, ge=0)
    """Attesa dopo la distillazione, in pulse."""


class BrewFile(BaseModel):
    """Un file `brew*.yaml`: l'elenco delle ricette."""

    model_config = ConfigDict(extra="forbid")

    recipes: list[Recipe]
