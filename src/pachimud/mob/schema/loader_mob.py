import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from pachimud.character.enums import Sex
from pachimud.character.race.enums import ResistanceFlags
from pachimud.common.helpers.area import AreaName
from pachimud.common.helpers.enum_helpers import validate_enum_name
from pachimud.mob.schema.extra_fields import MOB_FIELDS
from pachimud.mount.schema import StableProto
from pachimud.shop.schema import ShopProto
from pachimud.trigger.schema import Trigger

_DICE_RE = re.compile(r"^\s*-?\d+d-?\d+\+-?\d+\s*$")


MobPosition = Literal["SLEEPING", "RESTING", "SITTING", "STANDING"]
"""Le posizioni di partenza ammesse per un mob (la posizione `di default`)."""


class MobNoise(BaseModel):
    """Il mob rumoroso: ogni tanto emette un suono nella sua stanza (vicino) e nelle adiacenti (lontano)."""

    near: str = ""
    """Testo mostrato a chi e' nella stanza del mob."""
    far: str = ""
    """Testo mostrato a chi e' in una stanza adiacente raggiungibile senza porte chiuse."""
    chance: int = Field(default=3, ge=1, le=100)
    """Probabilita' percentuale a ogni giro dei mob (scelta di PachiMud)."""


class LoaderMob(BaseModel):
    model_config = ConfigDict(extra="allow")  # i campi delle estensioni (`extra_fields.py`); gli altri sconosciuti restano ignorati dal gioco

    vnum: int
    area: Optional[AreaName] = None
    """Se manca, vale l'`area` del file o, in sua assenza, il suffisso del nome file (`mobs_<area>.yaml`)."""
    keywords: str
    name: Optional[str] = Field(
        default="", description="Nome del mob mostrato nei messaggi (come `short_description`)"
    )
    short_description: str
    long_description: str
    detailed_description: str
    level: int
    thac0: int
    attacks: int = 1
    """Attacchi per round ."""
    armor_class: int
    hp_dice: str
    """Notazione dadi ROM `XdY+Z` (es. `3d8+10`) — `Mob.from_proto` ne tira i punti ferita iniziali."""
    damage_dice: str
    """Come `hp_dice`, per `damage_dice_count`/`damage_die_size`/`damage_bonus`."""
    strength: int = 0
    dexterity: int = 0
    constitution: int = 0
    intelligence: int = 0
    wisdom: int = 0
    charisma: int = 0
    """Le sei statistiche: 0 = non impostata."""
    gold: int = 0
    experience: int = 0
    sex: str = "NEUTRAL"
    flags: list[str] = []
    position: MobPosition = "STANDING"
    """Posizione di default: quella in cui nasce a ogni reset e a cui torna a fine combattimento."""
    clan_id: Optional[str] = None
    """Clan del mob (`znum + n`, es. `2011`): i mob dello stesso clan non si attaccano ne' si odiano, qualunque cosa dicano
    i loro flag. Un numero nel YAML vale come testo; `0` o vuoto = nessun clan."""
    noise: Optional[MobNoise] = None
    """Mob rumoroso: suono vicino e lontano; `None` = silenzioso."""
    alignment: int = 0
    race_id: Optional[str] = None
    """Id di una razza in `definitions/races/*.yaml` (anche mob_only). `None`: non impostata."""
    class_id: Optional[str] = None
    """Id di una classe in `definitions/classes/*.yaml` — estensione non-ROM, il mob non ne ha
    bisogno per combattere (le sue stat vengono da questo stesso file). `None`: nessuna classe."""
    debuff_skill_id: Optional[str] = None
    persona: str = ""
    """Chi e' il mob, per il dialogo con l'LLM (`llm.enabled`): carattere, cosa sa, come parla. Vuoto: il mob non risponde."""
    shop_id: Optional[str] = None
    """Id di un negozio dei vecchi file: non fa niente; un negoziante ha il campo `shop`."""
    shop: Optional[ShopProto] = None
    """Il negozio di questo mob: cosa vende e compra, prezzi, orari. `None`: non e' un negoziante."""
    quest_ids: list[str] = []
    is_banker: bool = False
    postmaster: bool = False
    """E' l'impiegato dell'ufficio postale: in sua presenza funzionano `mail`, `check` e `receive`."""
    receptionist: bool = False
    """E' il receptionist di una locanda: in sua presenza funzionano `rent` e `offer`."""
    weapon_immunity: Optional[int] = Field(default=None, ge=0, le=4)
    """0 (serve un'arma magica) o 1-4: immune alle armi che non hanno almeno quel bonus magico. `None`: nessuna."""
    affects: list[str] = []
    """Effetti permanenti del mob (nomi come `FLYING`, `SANCTUARY`, `INVISIBLE`, `DETECT_INVIS`...): attivi sempre, non scadono e
    nessuna dissolvenza li toglie (come `affected_by` della razza). Il mob li ha anche se la sua razza non li ha."""
    immunity: list[str] = []
    resistance: list[str] = []
    vulnerability: list[str] = []
    """Immunita' (danno nullo), resistenze (meta') e vulnerabilita' (doppio) del mob, nomi di `ResistanceFlags` come nelle razze
    (`FIRE`, `COLD`, `SLASH`...); si sommano a quelle della razza."""
    breath: list[str] = []
    """Soffi del mob: nomi di soffi registrati (`fire`, `frost`, `acid`, `gas`, `lightning`...; un'estensione
    ne aggiunge con `pachimud.fight.breath.breath_weapon`); in combattimento ne usa uno a caso, pagando `breath_cost` di mana."""
    breath_cost: Optional[int] = Field(default=None, ge=0)
    """Il `cost` della tabella: mana per soffio (il mana puo' scendere sotto zero); se manca vale `balance.combat.breath_cost`."""
    teaches_class_ids: Optional[list[str]] = None
    teaches_skill_ids: Optional[list[str]] = None
    spec: Optional[str] = None
    """Procedura speciale in snake_case, es. `guardia_cittadina`: un nome del catalogo (`specs.json`) o di una
    spec registrata da un'estensione. `validate` controlla il nome; le spec riservate senza comportamento sono inerti (`spec-inert`)."""
    stable: Optional[StableProto] = None
    """Le cavalcature personali in vendita (spec `stalliere`, `docs/cavalcature.md`)."""
    triggers: list[Trigger] = []
    """Script del mob (`docs/trigger.md`): a un evento (`speech`, `greet`, `give`, `random`, `death`) esegue dei comandi."""

    @model_validator(mode="after")
    def _check_extension_fields(self) -> "LoaderMob":
        """Valida con il loro modello i campi registrati dalle estensioni (`mob_field`)."""
        for key, value in (self.model_extra or {}).items():
            if key in MOB_FIELDS and not isinstance(value, MOB_FIELDS[key]):
                self.model_extra[key] = MOB_FIELDS[key].model_validate(value)  # type: ignore[index]
        return self

    @field_validator("hp_dice", "damage_dice")
    @classmethod
    def _check_dice(cls, v: str) -> str:
        if not _DICE_RE.match(v):
            raise ValueError(f"formato dadi non valido {v!r}, atteso 'XdY+Z' (es. '3d8+10')")
        return v.strip()

    @field_validator("position", mode="before")
    @classmethod
    def _upper_position(cls, v: object) -> object:
        return v.strip().upper() if isinstance(v, str) else v

    @field_validator("clan_id", mode="before")
    @classmethod
    def _clan_text(cls, v: object) -> object:
        return None if v in (None, "", 0, "0") else str(v)

    @field_validator("affects")
    @classmethod
    def _check_affects(cls, v: list[str]) -> list[str]:
        return [a.strip().upper() for a in v]

    @field_validator("immunity", "resistance", "vulnerability")
    @classmethod
    def _check_resistances(cls, v: list[str]) -> list[str]:
        return [validate_enum_name(ResistanceFlags, a) for a in v]

    @field_validator("sex")
    @classmethod
    def _check_sex(cls, v: str) -> str:
        return validate_enum_name(Sex, v)


class LoaderMobsFile(BaseModel):
    area: Optional[AreaName] = None
    mobs: list[LoaderMob] = []
