"""Il formato di `gather*.yaml`: i giacimenti di materie prime (`docs/raccolta.md`)."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from pachimud.common.helpers.enum_helpers import validate_enum_name
from pachimud.zone.room.enums import SectorType

NAME = re.compile(r"^\w+$")


class Yield(BaseModel):
    """Una materia prima che il giacimento puo' dare: il prototipo di oggetto e il suo peso nel sorteggio."""

    model_config = ConfigDict(extra="forbid")

    vnum: int
    weight: int = Field(default=1, ge=1)


class Deposit(BaseModel):
    """Un giacimento: dove vale (stanze e/o tipi di terreno), cosa da', con quale probabilita' e come si rigenera."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=NAME.pattern)
    rooms: list[int] = []
    """Vnum delle stanze coperte."""
    sectors: list[str] = []
    """Tipi di terreno (`FOREST`, `HILLS`...) coperti: ogni stanza del genere e' un giacimento a se' (scorta propria)."""
    yields: list[Yield] = Field(min_length=1)
    chance: int = Field(default=60, ge=1, le=100)
    """Probabilita' percentuale che un tentativo trovi qualcosa."""
    stock: int = Field(default=5, ge=1)
    """Quante raccolte riuscite prima che la stanza sia esaurita."""
    respawn: int = Field(default=600, ge=1)
    """Secondi dall'esaurimento al ritorno della scorta piena."""
    wait: int = Field(default=12, ge=0)
    """Pulse di attesa dopo ogni tentativo (12 pulse sono circa 3 secondi)."""
    move: int = Field(default=5, ge=0)
    """Punti movimento che costa ogni tentativo."""

    @field_validator("sectors")
    @classmethod
    def _check_sectors(cls, v: list[str]) -> list[str]:
        """I nomi devono essere settori veri."""
        return [validate_enum_name(SectorType, s) for s in v]

    @model_validator(mode="after")
    def _where(self) -> "Deposit":
        """Un giacimento senza stanze ne' terreni non servirebbe a nulla."""
        if not self.rooms and not self.sectors:
            raise ValueError("serve almeno una stanza (`rooms`) o un tipo di terreno (`sectors`)")
        return self


class GatherFile(BaseModel):
    """Un file `gather*.yaml`."""

    model_config = ConfigDict(extra="forbid")

    deposits: list[Deposit] = []
