"""Il formato di `expedition*.yaml`: le spedizioni di clan (`docs/spedizioni-di-clan.md`)."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

NAME = re.compile(r"^\w+$")


class Expedition(BaseModel):
    """Una spedizione: la stanza d'ingresso, le stanze dove i mob uccisi danno scalpi e le regole."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=NAME.pattern)
    name: str
    room: int
    """Stanza dove sono portati i partecipanti."""
    rooms: list[int] = Field(default_factory=list)
    """Stanze dove i mob uccisi danno uno scalpo (vuoto: solo `room`)."""
    goal: int = Field(default=10, ge=1)
    """Scalpi del clan che chiudono la spedizione con successo."""
    gather: int = Field(default=120, ge=1)
    """Secondi per unirsi alla spedizione dal lancio."""
    duration: int = Field(default=1800, ge=1)
    """Secondi di spedizione dopo il raduno."""
    glory_win: int = Field(default=15, ge=0)
    """Gloria al clan se l'obiettivo e' raggiunto."""
    glory_scalp: int = Field(default=1, ge=0)
    """Gloria al clan per ogni scalpo, anche senza successo."""


class ExpeditionFile(BaseModel):
    """Un file `expedition*.yaml`."""

    model_config = ConfigDict(extra="forbid")

    expeditions: list[Expedition]
