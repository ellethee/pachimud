"""Il formato di `joust*.yaml`: le arene delle giostre di clan (`docs/giostre.md`)."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

NAME = re.compile(r"^\w+$")


class Arena(BaseModel):
    """Un'arena: le due stanze di partenza (una per squadra) e le regole della giostra che ci si tiene."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=NAME.pattern)
    name: str
    room_a: int
    """Stanza di partenza della squadra che lancia la sfida."""
    room_b: int
    """Stanza di partenza della squadra sfidata."""
    max_size: int = Field(default=10, ge=1)
    """Giocatori per squadra, al massimo."""
    offer: int = Field(default=60, ge=1)
    """Secondi che il clan sfidato ha per accettare."""
    prepare: int = Field(default=30, ge=0)
    """Secondi in arena prima che si possa combattere."""
    duration: int = Field(default=600, ge=1)
    """Secondi di combattimento."""
    glory_win: int = Field(default=10, ge=0)
    glory_loss: int = Field(default=5, ge=0)
    """Gloria data al clan vincitore e tolta allo sconfitto (pareggio: nulla)."""


class JoustFile(BaseModel):
    """Un file `joust*.yaml`."""

    model_config = ConfigDict(extra="forbid")

    arenas: list[Arena]
