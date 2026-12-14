from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from pachimud.common.helpers.area import AreaName
from pachimud.trigger.schema import Trigger
from pachimud.common.helpers.enum_helpers import validate_enum_name

from ..enums import Direction, DoorFlag, SectorType


OPEN_COMMANDS = ("pull", "push", "lift", "turn", "twist", "dig", "cut")
"""I comandi che possono aprire una porta ."""


class RoomExitProto(BaseModel):
    target_vnum: Optional[int] = None
    description: Optional[str] = None
    keywords: Optional[str] = None
    is_male: bool = False  # genere grammaticale del nome dell'uscita (EX_MALE): "il portone" / "la porta"
    door_flag: str = "NONE"
    is_open: bool = True
    is_locked: bool = False
    key_vnum: Optional[int] = None
    open_cmd: Optional[str] = None
    """Comando che apre e chiude la porta al posto di `open`/`close`: `pull`, `push`, `lift`, `turn`,
    `twist`, `dig` o `cut`. Vuoto: una porta normale."""
    climb: bool = False
    """Uscita da scalare (`EX_CLIMB`): si attraversa solo con `climb` (o volando)."""

    @field_validator("open_cmd")
    @classmethod
    def _check_open_cmd(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in OPEN_COMMANDS:
            raise ValueError(f"open_cmd deve essere uno di {', '.join(OPEN_COMMANDS)}")
        return v

    @field_validator("door_flag")
    @classmethod
    def _check_door_flag(cls, v: str) -> str:
        return validate_enum_name(DoorFlag, v)


class ExtraDescriptionProto(BaseModel):
    keywords: str
    text: str


CURRENT_SECTORS = ("WATER_SWIM", "WATER_NOSWIM", "UNDERWATER")
"""I settori in cui e' ammessa la corrente d'acqua (Acqua con barca, Subacqueo e Acqua a nuoto di PachiMud)."""


class RoomCurrent(BaseModel):
    """Corrente d'acqua: ogni `speed` pulse trascina verso `direction` i personaggi e gli oggetti a terra."""

    speed: int = Field(default=30, ge=1)
    """Pulse tra due spinte (valori tipici 15, 30, 45, 60: 15 pulse sono circa 4 secondi)."""
    direction: str = "NORTH"
    """Direzione in cui trascina."""

    @field_validator("direction")
    @classmethod
    def _check_direction(cls, v: str) -> str:
        return validate_enum_name(Direction, v)


class RoomTeleport(BaseModel):
    """Stanza teletrasporto: ogni `time` pulse porta chi e' in stanza nella stanza `room`."""

    time: int = Field(default=60, ge=1)
    """Pulse prima del teletrasporto (di solito un multiplo di 15: 15 pulse sono circa 4 secondi)."""
    room: int
    """Vnum della stanza di destinazione."""
    look: bool = False
    """Dopo il teletrasporto fa guardare la nuova stanza (altrimenti non la mostra)."""
    countdown: Optional[int] = Field(default=None, ge=1)
    """Conto alla rovescia: negli ultimi `countdown` passi da 15 pulse avvisa chi e' in stanza (il funzionamento non e' documentato
    di preciso: scelta di PachiMud)."""
    random_time: bool = False
    """Il tempo e' casuale, da 1 a `time` pulse a ogni giro."""
    no_mob: bool = False
    """Non teletrasporta i mob (ma i seguaci di chi parte si')."""
    no_objects: bool = False
    """Non teletrasporta gli oggetti a terra."""


class RoomProto(BaseModel):
    vnum: int
    name: str
    enabled: bool = True
    description: str
    sector_type: str = "INSIDE"
    flags: list[str] = []
    heal_rate: int = 100
    mana_rate: int = 100
    climate: Optional[Literal["temperate", "desert", "arctic"]] = None
    """Il clima di questa stanza (come `climate` della zona); vuoto: eredita quello della zona."""
    clan_id: Optional[str] = None
    owner: Optional[str] = None
    area: Optional[AreaName] = None
    exits: dict[str, RoomExitProto] = {}
    extra_descriptions: list[ExtraDescriptionProto] = []
    spec: Optional[str] = None
    """Procedura speciale in snake_case, es. `guardia_cittadina`: un nome del catalogo (`specs.json`) o di una
    spec registrata da un'estensione. `validate` controlla il nome; le spec riservate senza comportamento sono inerti (`spec-inert`)."""
    triggers: list[Trigger] = []
    """Script della stanza (`docs/trigger.md`): `enter`, `exit`, `speech`; le azioni sono `mpecho`, `mpechoat`, `mpechoaround`."""
    current: Optional[RoomCurrent] = None
    """Corrente d'acqua (solo nei settori `WATER_SWIM`, `WATER_NOSWIM` e `UNDERWATER`): trascina personaggi e oggetti."""
    teleport: Optional[RoomTeleport] = None
    """Stanza teletrasporto: a intervalli regolari porta personaggi e oggetti in un'altra stanza."""

    @field_validator("sector_type")
    @classmethod
    def _check_sector_type(cls, v: str) -> str:
        return validate_enum_name(SectorType, v)

    @model_validator(mode="after")
    def _check_current_sector(self) -> "RoomProto":
        if self.current is not None and self.sector_type not in CURRENT_SECTORS:
            raise ValueError(f"la corrente d'acqua vale solo nei settori {', '.join(CURRENT_SECTORS)}, non in {self.sector_type}")
        return self

    @model_validator(mode="after")
    def _check_exit_directions(self) -> "RoomProto":
        normalized: dict[str, RoomExitProto] = {}
        for key, exit_ in self.exits.items():
            normalized[validate_enum_name(Direction, key)] = exit_
        self.exits = normalized
        return self


class LoaderRoomsFile(BaseModel):
    area: Optional[AreaName] = None
    rooms: list[RoomProto] = []
