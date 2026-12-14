"""Il formato di `deities*.yaml`: le divinita' del mondo (`docs/favori.md`)."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

NAME = re.compile(r"^\w+$")


class Gift(BaseModel):
    """Un dono (`favor` positivo: chi ha almeno quel favore lo riceve) o una maledizione (`favor` negativo: chi e' a quel favore o sotto)."""

    model_config = ConfigDict(extra="forbid")

    favor: int = Field(ge=-1000, le=1000)
    affect: str = Field(pattern=r"^[A-Z_]+$")
    """Nome dell'alterazione, in `SCREAMING_SNAKE` (e' quello che `affects` mostra)."""
    duration: int = Field(default=24, ge=1)
    """Tick di durata."""
    mods: dict[str, int] = Field(default_factory=dict)
    """Punteggi cambiati (`ac`, `hitroll`, `damroll`, `strength`, `saving_<tipo>`...), come `apply_affect`."""

    @field_validator("favor")
    @classmethod
    def _not_zero(cls, value: int) -> int:
        if value == 0:
            raise ValueError("il favore di un dono non puo' essere 0")
        return value


class Deity(BaseModel):
    """Una divinita': chi la serve guadagna favore con offerte, preghiere e azioni a lei gradite."""

    model_config = ConfigDict(extra="forbid")

    id: str
    """Identificatore (lettere, cifre, `_`): quello di `devote` e di `isfavorprofile`."""
    name: str
    description: str = ""
    alignment: Literal["good", "neutral", "evil"] = "neutral"
    """Gradisce chi uccide l'allineamento opposto e ripudia chi uccide il proprio; `neutral` solo con `enemies`/`allies`."""
    enemies: list[int] = Field(default_factory=list)
    """Vnum di mob che uccidere da' +2 (oltre al loro allineamento)."""
    allies: list[int] = Field(default_factory=list)
    """Vnum di mob che uccidere toglie -5."""
    liked: list[str] = Field(default_factory=list)
    """Tipi di oggetto (`object_type`, es. `WEAPON`) che valgono il doppio quando si offrono."""
    gifts: list[Gift] = Field(default_factory=list)
    min_alignment: int | None = Field(default=None, ge=-1000, le=1000)
    max_alignment: int | None = Field(default=None, ge=-1000, le=1000)
    """Allineamento minimo e massimo di chi sceglie la divinita' (solo alla scelta con `devote`); senza, nessun vincolo."""
    drift: int = Field(default=5, ge=0)
    """Punti di allineamento che il giocatore sposta verso la divinita' per ogni uccisione gradita (e nel verso opposto per una sgradita); 0 lo spegne; una divinita' `neutral` non sposta."""

    @model_validator(mode="after")
    def _range_ok(self) -> "Deity":
        if self.min_alignment is not None and self.max_alignment is not None and self.min_alignment > self.max_alignment:
            raise ValueError("min_alignment e' maggiore di max_alignment")
        return self

    @field_validator("id")
    @classmethod
    def _id_ok(cls, value: str) -> str:
        if not NAME.fullmatch(value):
            raise ValueError("l'identificatore ha solo lettere, cifre e _")
        return value.lower()


class DeityFile(BaseModel):
    """Un file `deities*.yaml`."""

    model_config = ConfigDict(extra="forbid")

    deities: list[Deity]
