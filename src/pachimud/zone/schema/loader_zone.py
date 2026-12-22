from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from pachimud.common.helpers.area import AreaName
from pachimud.common.helpers.enum_helpers import validate_enum_name

from ..enums import ZoneResetMode


class LoaderResetContent(BaseModel):
    """Un oggetto senza stanza: dentro un contenitore o nell'inventario di un mob."""

    obj_vnum: int
    count: int = Field(1, ge=1)
    """Quante copie caricare: come ripetere la voce `count` volte (ognuna rispetta `max_existing`, `room_limit` e `repop_percent`)."""
    max_existing: int | None = None
    """Copie massime nel mondo; `None` = nessun limite (merce dei negozianti, equipaggiamento)."""
    repop_percent: list[Annotated[float, Field(ge=0, le=100)]] = []
    """Repop a percentuale: probabilita' di caricare la 1a, la 2a, la 3a... copia esistente nel mondo; l'ultimo valore
    vale per tutte le successive (es. `[90, 70, 10, 30, 1, 0.1]`). Vuoto = sempre, entro `max_existing`; se c'e' anche `max_existing`
    resta il tetto."""
    contains: list["LoaderResetContent"] = []


class LoaderResetObject(LoaderResetContent):
    """Un oggetto a terra in una stanza."""

    room_vnum: int
    room_limit: int


class LoaderResetObjectInventory(LoaderResetContent):
    wear_slot: Optional[str] = None
    """Posizione in cui lo indossa (es. `WIELD`); `None` = resta nell'inventario."""


class LoaderResetMob(BaseModel):
    mob_vnum: int
    count: int = Field(1, ge=1)
    """Quante copie caricare: come ripetere la voce `count` volte (ognuna rispetta `max_existing`, `room_limit` e `repop_percent`)."""
    max_existing: int
    room_vnum: int
    room_limit: int
    repop_percent: list[Annotated[float, Field(ge=0, le=100)]] = []
    """Come per gli oggetti: probabilita' per la 1a, 2a, 3a... copia del mob nel mondo (l'ultima vale per le successive)."""
    inventory: list[LoaderResetObjectInventory] = []


class LoaderResetDoor(BaseModel):
    room_vnum: int
    state: str = "OPEN"
    direction: str = "NORTH"


class LoaderReset(BaseModel):
    mobs: list[LoaderResetMob] = []
    objects: list[LoaderResetObject] = []
    doors: list[LoaderResetDoor] = []


class LoaderResetFile(BaseModel):
    area: Optional[AreaName] = None
    resets: LoaderReset


class LoaderZone(BaseModel):
    zone_id: str
    vnum: int
    name: str
    builder: str
    description: str = ""
    bottom_vnum: int
    top_vnum: int
    email: str = ""
    """Email dell'autore: per contattarlo, il gioco non la usa."""
    difficulty: str = ""
    """Difficolta' media per cui la zona e' stata pensata (testo libero); il gioco
    non la usa."""
    civilized: bool = False
    """Zona civilizzata: ci si parla in Comune a prescindere dalle lingue di chi c'e' (come in una citta')."""
    max_level: int = 50
    """Livello massimo di accesso: chi ha un livello maggiore non vi entra a piedi da un'altra zona
    (immortali esclusi); 50 = nessun limite per i mortali."""
    lifespan_minutes: int = 30
    reset_mode: str = "ALWAYS"
    """`ALWAYS` (resetta sempre), `EMPTY` (solo senza giocatori dentro) o `NEVER` (solo all'avvio, poi mai)."""
    climate: Literal["temperate", "desert", "arctic"] = "temperate"
    """Il tempo che fa fuori: sabbia e vento nel deserto, neve al polo, pioggia altrove."""
    enabled: bool = True
    prototypes_only: bool = False
    """Zona di soli prototipi (mob e oggetti, per es. quelli che le magie evocano): niente stanze ne' reset, e i prototipi si
    caricano subito all'avvio invece che alla prima visita di una stanza."""
    extends_zone: Optional[int] = None
    """Vnum di una zona gia' definita (in un altro strato di contenuti) a cui questa cartella si aggiunge: stanze, oggetti,
    mob e reset si fondono con i suoi (stesso vnum = sostituisce) invece di creare una zona nuova."""

    @field_validator("reset_mode")
    @classmethod
    def _check_reset_mode(cls, v: str) -> str:
        return validate_enum_name(ZoneResetMode, v)
