from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, RootModel, model_validator


class GMCPBaseModel(BaseModel):
    """Classe base per forzare la validazione tollerante e le chiavi lowercase."""

    model_config = ConfigDict(populate_by_name=True, arbitrary_types_allowed=True)

    @model_validator(mode="before")
    @classmethod
    def lower_keys(cls, data: Any) -> Any:
        """Porta le chiavi del dizionario in minuscolo prima della validazione; il resto passa invariato."""
        if isinstance(data, dict):
            return {k.lower(): v for k, v in data.items()}
        return data


class CoreHello(GMCPBaseModel):
    client: str = Field(..., description="Nome del client MUD, es. Mudlet")
    version: str = Field(..., description="Versione del client")


class CoreSupports(RootModel[List[str]]):
    """Payload di `Core.Supports.Set/Add/Remove`: un array di stringhe, es. `["Char 1", "Room.Info 1"]`."""


class CharVitals(GMCPBaseModel):
    hp: int = Field(..., description="Punti ferita attuali")
    maxhp: int = Field(..., description="Punti ferita massimi")
    mp: int = Field(..., description="Mana attuale")
    maxmp: int = Field(..., description="Mana massimo")
    mvs: Optional[int] = Field(default=None, description="Movimento/Stamina attuale")
    maxmvs: Optional[int] = Field(default=None, description="Movimento massimo")


class CharStatus(GMCPBaseModel):
    name: str = Field(..., description="Nome del personaggio")
    level: int = Field(..., description="Livello attuale")
    gold: int = Field(default=0, description="Monete d'oro possedute")
    xp: int = Field(default=0, description="Esperienza attuale")
    next_xp: int = Field(default=0, description="Esperienza necessaria per il livello successivo")




class RoomInfo(GMCPBaseModel):
    vnum: int = Field(..., description="ID numerico virtuale e univoco della stanza")
    name: str = Field(..., description="Nome testuale della stanza")
    zone: str = Field(..., description="Area o regione geografica del MUD")
    terrain: str = Field(..., description="Tipo di terreno, es: city, forest, inside")
    exits: Dict[str, int] = Field(
        default_factory=dict,
        description="Dizionario delle uscite disponibili. Chiave: direzione ('n', 's'), Valore: VNUM di destinazione",
    )
