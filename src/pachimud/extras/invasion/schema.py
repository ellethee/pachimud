"""Lo schema YAML delle invasioni di zona (file `invasion*.yaml` nella cartella della zona invasa, `docs/invasioni.md`)."""

from pydantic import BaseModel, Field, model_validator

MAX_DURATION = 30
"""Durata massima di un'invasione in minuti reali (manuale 9.9.1)."""


class LoaderInvader(BaseModel):
    """Un tipo di invasore: il prototipo del mob, quanti ne arrivano (a caso tra `min` e `max`) e quanto scalpo vale ciascuno."""

    mob: int
    """Vnum del prototipo (di solito in una zona di soli prototipi)."""
    min: int = Field(default=1, ge=1)
    max: int = Field(default=1, ge=1)
    scalps: float = Field(default=1.0, gt=0, le=10)
    """Scalpi (frazionari) che vale l'uccisione di un invasore: 1.0 se lo uccide un solo personaggio (manuale 9.9.2)."""

    @model_validator(mode="after")
    def _check(self) -> "LoaderInvader":
        if self.max < self.min:
            raise ValueError("max deve essere almeno min")
        return self


class LoaderInvasion(BaseModel):
    """Un'invasione possibile della zona che contiene il file."""

    id: str = Field(pattern=r"^\w+$")
    """Unico nel mondo (`saed`)."""
    name: str = ""
    """Il nome mostrato (`La citta' di Saed`); vuoto: il nome della zona."""
    entry_rooms: list[int] = Field(min_length=1)
    """Vnum delle stanze dove compaiono gli invasori."""
    invaders: list[LoaderInvader] = Field(min_length=1)
    """I tipi di invasore: a ogni invasione ne escono a caso alcuni, ciascuno in un numero a caso (il manuale: numero, potenza e tipologia casuali)."""
    weight: int = Field(default=1, ge=1)
    """Peso nell'estrazione di quale zona viene invasa."""
    duration_minutes: int = Field(default=MAX_DURATION, ge=1, le=MAX_DURATION)
    """Durata massima; finisce prima se tutti gli invasori sono morti."""
    siege_rooms: list[int] = []
    """Assedio: le stanze che gli invasori marciano a occupare (restando nella zona); vuoto = vagano come mob normali."""
    siege_threshold: int = Field(default=3, ge=1)
    """Con tanti invasori insieme nelle `siege_rooms` l'assedio riesce e l'invasione finisce (i difensori non ottengono altro)."""


class LoaderReward(BaseModel):
    """Un premio acquistabile dal mastro fabbro (mob con `spec: fabbro`) in cambio di scalpi."""

    id: str = Field(pattern=r"^\w+$")
    object: int
    """Vnum dell'oggetto consegnato."""
    cost: int = Field(ge=1)
    """Scalpi interi."""


class LoaderInvasionsFile(BaseModel):
    """Un file `invasion*.yaml`."""

    invasions: list[LoaderInvasion] = []
    rewards: list[LoaderReward] = []
