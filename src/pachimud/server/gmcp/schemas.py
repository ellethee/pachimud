from typing import Any, Dict, List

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
    ep: int = Field(default=0, description="Movimento (endurance) attuale")
    maxep: int = Field(default=0, description="Movimento massimo")
    mv: int = Field(default=0, description="Movimento attuale (stesso valore di `ep`: il nome che legge la barra MV di mudlet-base-ui)")
    maxmv: int = Field(default=0, description="Movimento massimo (stesso valore di `maxep`)")
    nl: int = Field(default=0, description="Percentuale di esperienza gia' fatta verso il livello successivo (0-100; 0 senza classe o al massimo)")


class CharStatus(GMCPBaseModel):
    name: str = Field(..., description="Nome del personaggio")
    level: int = Field(..., description="Livello attuale")
    max_level: int = Field(default=0, description="Livello piu' alto raggiunto in una classe (con piu' classi)")
    gold: int = Field(default=0, description="Monete d'oro possedute")
    xp: int = Field(default=0, description="Esperienza attuale")
    next_xp: int = Field(default=0, description="Esperienza che manca al livello successivo (negativa se l'ha gia' superata: si sale in gilda; 0 senza classe o al massimo)")
    position: str = Field(default="standing", description="Postura in minuscolo: standing, sitting, resting, sleeping, fighting, mounted...")
    alignment: int = Field(default=0, description="Allineamento, da -1000 (malvagio) a 1000 (buono)")
    armor_class: int = Field(default=100, description="Classe d'armatura: piu' e' bassa, piu' si e' protetti (100 = nudo)")
    hitroll: int = Field(default=0, description="Bonus al colpire (forza, effetti, oggetti)")
    damroll: int = Field(default=0, description="Bonus al danno (forza, effetti, oggetti)")
    hunger: int = Field(default=0, description="Fame: scende di un punto a ogni tick; -1 se non cambia mai")
    thirst: int = Field(default=0, description="Sete: come la fame")
    drunk: int = Field(default=0, description="Ubriachezza: 0 sobrio; -1 se non cambia mai")


class RoomInfo(GMCPBaseModel):
    """`Room.Info` con i nomi dei MUD IRE (`num`, `area`, `environment`, `details`), che il mapper di Mudlet legge."""

    num: int = Field(..., description="Numero virtuale (vnum) univoco della stanza")
    name: str = Field(..., description="Nome testuale della stanza")
    area: str = Field(..., description="Zona (area geografica) della stanza")
    environment: str = Field(..., description="Terreno, es: city, forest, inside")
    details: List[str] = Field(default_factory=list, description="Flag della stanza in minuscolo (indoors, dark, nomagic...)")
    exits: Dict[str, int] = Field(
        default_factory=dict,
        description="Uscite visibili. Chiave: direzione ('n', 'e', 's', 'w', 'u', 'd'), valore: numero della stanza di destinazione",
    )
    doors: Dict[str, str] = Field(
        default_factory=dict, description="Stato delle porte, solo per le uscite che ne hanno una: open, closed o locked",
    )


class CharName(GMCPBaseModel):
    """`Char.Name` (standard IRE)."""

    name: str = Field(..., description="Nome del personaggio")
    fullname: str = Field(..., description="Nome seguito dal titolo")


class CharInfo(GMCPBaseModel):
    """`Char.Info`: chi e' il personaggio. Gli id sono neutri, i `*_name` sono nella lingua del giocatore."""

    name: str = Field(..., description="Nome del personaggio")
    race: str = Field(default="", description="Id della razza")
    race_name: str = Field(default="", description="Nome della razza")
    class_: str = Field(default="", alias="class", description="Id della classe principale")
    class_name: str = Field(default="", description="Nome della classe principale")
    sex: str = Field(default="neutral", description="male, female o neutral")
    clan: str | None = Field(default=None, description="Sigla del clan (omessa senza clan)")


class CharAttributes(GMCPBaseModel):
    """`Char.Attributes`: i sei punteggi."""

    str_: int = Field(..., alias="str", description="Forza")
    int_: int = Field(..., alias="int", description="Intelligenza")
    wis: int = Field(..., description="Saggezza")
    dex: int = Field(..., description="Destrezza")
    con: int = Field(..., description="Costituzione")
    cha: int = Field(..., description="Carisma")


class CharResistances(GMCPBaseModel):
    """`Char.Resistances`: id (in minuscolo) delle resistenze e delle immunita' di razza, oggetti ed effetti."""

    resist: List[str] = Field(default_factory=list, description="Resistenze (`fire`, `cold`...)")
    immune: List[str] = Field(default_factory=list, description="Immunita'; `haste_slow` se haste e slow non hanno effetto")


class WorldClock(GMCPBaseModel):
    """`World.Clock`: l'ora del mondo, con i nomi dei campi di `IRE.Time`."""

    hour: int = Field(..., description="Ora (0-23)")
    day: int = Field(..., description="Giorno del mese, da 1")
    month: int = Field(..., description="Mese, da 1")
    mon: str = Field(..., description="Nome del mese nella lingua del giocatore")
    year: int = Field(..., description="Anno")
    phase: str = Field(..., description="night, dawn, morning, afternoon o evening")


class WorldSky(GMCPBaseModel):
    """`World.Sky`: il cielo."""

    sky: str = Field(..., description="clear, cloudy, rain o lightning")


class ItemsContents(GMCPBaseModel):
    """`Char.Items.Contents <id>`: il client manda il numero di un contenitore (come numero o come stringa); arriva come `value`."""

    value: int = Field(..., description="Il `id` del contenitore")


class ChannelEnable(GMCPBaseModel):
    """`Comm.Channel.Enable`/`Disable "<canale>"` (standard IRE): il client manda il nome di un canale (arriva come `value`)."""

    value: str = Field(..., description="Il nome del canale (`gossip`, `auction`, `tell`, `shout`)")


class SkillsGet(GMCPBaseModel):
    """`Char.Skills.Get`: senza campi i gruppi, con `group` l'elenco, con `group` e `name` la scheda di una voce."""

    group: str | None = Field(default=None, description="Il gruppo (`spell` o `skill`)")
    name: str | None = Field(default=None, description="Il nome o l'id della voce")
