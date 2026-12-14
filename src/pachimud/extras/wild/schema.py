"""Lo schema YAML della wilderness (file `wild*.yaml` nella cartella di una zona)."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from pachimud.common.helpers.enum_helpers import validate_enum_name
from pachimud.zone.room.enums import Direction, SectorType

BLOCK_SIZE = 100000
"""Un blocco occupa i vnum `blocco * 100000 + x * 100 + y` (la formula usata anche dal client)."""
MAX_SIDE = 50
"""Lato massimo di un blocco: 50 x 50 celle."""
RESERVED = "@X "
"""Simboli che non sono terreni: `@` un'area di gioco (cella con un `links`), `X` chi guarda la mappa, lo spazio e' fuori mappa."""


class WildSpawn(BaseModel):
    """Un mob che compare a caso sulle celle di un terreno."""

    mob: int
    """Il vnum del prototipo."""
    max: int = Field(default=1, ge=1)
    """Quanti al massimo nel blocco: ogni ora-mud tornano quelli che mancano."""


class WildTerrain(BaseModel):
    """Un tipo di terreno: il simbolo che lo rappresenta sulla mappa e come sono le celle che lo usano."""

    name: str
    """Il nome della stanza (il titolo che si vede muovendosi)."""
    description: str = ""
    """La descrizione, mostrata da `guarda` (dopo un movimento si vede solo la mappa)."""
    sector_type: str = "FIELD"
    """Il settore (`SectorType`): decide il costo di movimento e chi puo' attraversarlo (acqua, aria...)."""
    flags: list[str] = []
    """I flag delle stanze (come `flags` di una stanza)."""
    spawns: list[WildSpawn] = []
    """I mob che compaiono a caso su questo terreno."""

    @field_validator("sector_type")
    @classmethod
    def _check_sector(cls, v: str) -> str:
        return validate_enum_name(SectorType, v)


class WildLink(BaseModel):
    """Un ingresso: la cella `x`,`y` e' un'area di gioco (`@`) e, andando verso `direction`, si entra nella stanza `target_vnum`."""

    x: int = Field(ge=0, lt=MAX_SIDE)
    y: int = Field(ge=0, lt=MAX_SIDE)
    direction: str = "NORTH"
    target_vnum: int
    """La stanza normale dove si entra: deve avere un'uscita verso il vnum della cella per tornare."""
    description: str = ""
    """Testo in piu' nella descrizione della cella (cosa si vede dell'area)."""

    @field_validator("direction")
    @classmethod
    def _check_direction(cls, v: str) -> str:
        return validate_enum_name(Direction, v)


class LoaderWildBlock(BaseModel):
    """Un blocco di wild: una griglia di simboli, una riga per `y` (la prima e' a nord), una colonna per `x` (la prima e' a ovest)."""

    block: int = Field(ge=1)
    """Numero del blocco: i vnum delle sue celle partono da `block * 100000`."""
    name: str
    terrains: dict[str, WildTerrain]
    """Simbolo (un carattere) -> terreno."""
    rows: list[str] = Field(min_length=1, max_length=MAX_SIDE)
    links: list[WildLink] = []
    neighbors: dict[Literal["NORTH", "EAST", "SOUTH", "WEST"], int] = {}
    """I blocchi contigui, per lato: dal bordo si passa nella cella corrispondente del bordo opposto."""

    @model_validator(mode="after")
    def _check_grid(self) -> "LoaderWildBlock":
        for symbol in self.terrains:
            if len(symbol) != 1 or symbol in RESERVED:
                raise ValueError(f"il simbolo '{symbol}' non e' valido: un solo carattere, e non {', '.join(repr(c) for c in RESERVED)}")
        width = len(self.rows[0])
        for y, row in enumerate(self.rows):
            if len(row) != width or width > MAX_SIDE:
                raise ValueError(f"la riga {y} e' lunga {len(row)}: tutte devono essere lunghe uguali e al massimo {MAX_SIDE}")
            if unknown := sorted({c for c in row if c not in self.terrains}):
                raise ValueError(f"riga {y}: simboli senza terreno ({', '.join(unknown)})")
        for link in self.links:
            if link.x >= width or link.y >= len(self.rows):
                raise ValueError(f"l'ingresso {link.x},{link.y} e' fuori dalla griglia {width}x{len(self.rows)}")
        return self


class LoaderWildFile(BaseModel):
    """Un file `wild*.yaml`."""

    blocks: list[LoaderWildBlock] = []
