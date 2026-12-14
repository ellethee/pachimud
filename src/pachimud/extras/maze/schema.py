"""Lo schema YAML dei labirinti (file `mazes*.yaml` nella cartella di una zona)."""

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from pachimud.common.helpers.enum_helpers import validate_enum_name
from pachimud.zone.room.enums import SectorType

MAX_SIDE = 50
"""Lato massimo della griglia: 50 x 50 celle."""
NAME = re.compile(r"^\w+$")
"""L'identificatore di un modello, quello che scrive `mpgenerate`."""


class MazePlace(BaseModel):
    """Un mob o un oggetto da mettere in celle a caso del labirinto."""

    model_config = ConfigDict(extra="forbid")

    vnum: int
    """Il vnum del prototipo."""
    count: int = Field(default=1, ge=1)
    """Quanti esemplari, ciascuno in una cella a caso (non l'ingresso)."""


class LoaderMaze(BaseModel):
    """Un modello di labirinto: dimensioni, aspetto delle celle, abitanti e durata."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=NAME.pattern)
    """L'identificatore (lettere, cifre, `_`): `mpgenerate <id>`."""
    name: str
    """Il nome di ogni cella."""
    description: str = ""
    """La descrizione di ogni cella."""
    width: int = Field(ge=2, le=MAX_SIDE)
    height: int = Field(ge=2, le=MAX_SIDE)
    sector_type: str = "INSIDE"
    flags: list[str] = []
    """Flag delle stanze (es. `DARK`, `NO_RECALL`)."""
    mobs: list[MazePlace] = []
    objects: list[MazePlace] = []
    exit_vnum: int | None = None
    """La stanza a cui porta l'uscita in fondo al labirinto; senza, la stanza che l'ha generato."""
    empty_minutes: int = Field(default=10, ge=1)
    """Dopo quanti minuti senza giocatori dentro l'istanza si distrugge da sola."""
    max_instances: int = Field(default=5, ge=1)
    """Quante istanze di questo modello possono esistere insieme."""

    @field_validator("sector_type")
    @classmethod
    def _sector(cls, value: str) -> str:
        """Il settore dev'essere uno vero."""
        return validate_enum_name(SectorType, value)


class LoaderMazeFile(BaseModel):
    """Un file `mazes*.yaml`."""

    model_config = ConfigDict(extra="forbid")

    mazes: list[LoaderMaze] = []
