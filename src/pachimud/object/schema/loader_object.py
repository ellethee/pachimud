"""Prototipi degli oggetti letti dai YAML: uno per tipo, con i loro `value[0..3]`
rinominati. `object_type` sceglie la classe; un campo che non appartiene al tipo e' un errore."""

from typing import Annotated, Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from pachimud.character.enums import Sex
from pachimud.common.helpers.area import AreaName
from pachimud.common.helpers.enum_helpers import validate_enum_name
from pachimud.config.balance import balance
from pachimud.object.schema.extra_fields import OBJECT_FIELDS
from pachimud.trigger.schema import Trigger
from pachimud.zone.room.schema.loader_room import ExtraDescriptionProto


ContainerFlag = Literal["CLOSEABLE", "PICKPROOF", "CLOSED", "LOCKED", "NO_WEIGHT"]
"""`NO_WEIGHT`: contenitore magico, il contenuto non pesa."""
Liquid = Literal[
    "water", "beer", "wine", "ale", "darkale", "whisky", "lemonade", "firebrt",
    "localspc", "slime", "milk", "tea", "coffee", "blood", "saltwater", "coke",
]  # fmt: skip
"""I liquidi, nell'ordine dei loro numeri (0-15)."""


class ObjectBaseProto(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vnum: int
    area: Optional[AreaName] = None
    """Se manca, vale l'`area` del file o, in sua assenza, il suffisso del nome file (`objects_<area>.yaml`)."""
    keywords: str
    short_description: str
    long_description: str
    action_description: Optional[str] = None
    weight: int = 0
    cost: int = 0
    rent: int = Field(default=0, ge=-1)
    """`cost_per_day` (Affitto): -1 = non affittabile (la locanda non lo tiene); da 5000 e' raro, da 20000
    leggendario (`rarity`)."""
    durability: int = Field(default=-1, ge=-1)
    """Durata ai fini del deterioramento (3 chiavi, 50 alto deperimento, 100 media, 200 alta); -1 = eterna. Dichiarata:
    il gioco non deteriora ancora gli oggetti."""
    min_level: Optional[int] = Field(default=None, ge=1, le=70)
    max_level: Optional[int] = Field(default=None, ge=1, le=70)
    """Livello minimo / massimo per equipaggiare l'oggetto (1-70); `None`: nessun limite."""
    sex: str = "NEUTRAL"
    """Sesso grammaticale dell'oggetto (`NEUTRAL`, `MALE`, `FEMALE`): solo per la declinazione dei testi."""
    material: Optional[Literal["METAL", "MINERAL", "ORGANIC"]] = None
    """Materiale (come i flag `METAL`/`MINERAL`/`ORGANIC`); dichiarato, senza effetti."""
    extra_flags: list[str] = []
    clan_id: Optional[str] = None
    """Sigla del clan (`Clan.tag`, minuscola) per cui vale il flag `CLAN_ONLY`: solo i suoi membri possono prenderlo, indossarlo,
    impugnarlo, afferrarlo o sacrificarlo. Senza questo campo il flag resta inerte."""
    ext: dict[str, Any] = Field(default_factory=dict, exclude=True)
    """I campi delle estensioni (`object_field`), validati e raccolti qui (nel YAML stanno al livello dell'oggetto, es. `market:`)."""
    wear_flags: list[str] = []
    affects: dict[str, int] = {}
    """`APPLY_*` -> modificatore, al massimo `balance.objects.max_affects`."""
    extra_descriptions: list[ExtraDescriptionProto] = []
    """Testi per `look <parola>`."""
    spec: Optional[str] = None
    """Procedura speciale in snake_case, es. `guardia_cittadina`: un nome del catalogo (`specs.json`) o di una
    spec registrata da un'estensione. `validate` controlla il nome; le spec riservate senza comportamento sono inerti (`spec-inert`)."""
    scripts: list[Trigger] = []
    """Script dell oggetto (campo `scripts` e non `triggers`, che nelle trappole sono le direzioni): `get`, `drop`, `wear`, `give`; le azioni sono `mpecho`, `mpechoat`, `mpechoaround`."""

    @property
    def rarity(self) -> Literal["common", "rare", "legendary"]:
        """Rarita' automatica dall'affitto: da `balance.objects.legendary_rent` leggendario, da `rare_rent` raro, altrimenti comune."""
        objects = balance.objects
        return "legendary" if self.rent >= objects.legendary_rent else "rare" if self.rent >= objects.rare_rent else "common"

    @model_validator(mode="before")
    @classmethod
    def _take_extension_fields(cls, data: Any) -> Any:
        """Toglie dal dizionario i campi registrati da un'estensione (`object_field`), li valida col loro modello e li mette in `ext`."""
        if isinstance(data, dict) and any(key in OBJECT_FIELDS for key in data):
            data = dict(data)
            ext = dict(data.get("ext") or {})
            for key in [k for k in data if k in OBJECT_FIELDS]:
                ext[key] = OBJECT_FIELDS[key].model_validate(data.pop(key))
            data["ext"] = ext
        return data

    @field_validator("clan_id", mode="before")
    @classmethod
    def _clan_tag(cls, v: object) -> object:
        return None if v in (None, "", 0, "0") else str(v).strip().lower()

    @field_validator("sex")
    @classmethod
    def _check_sex(cls, value: str) -> str:
        return validate_enum_name(Sex, value)

    @model_validator(mode="after")
    def _check_levels(self) -> "ObjectBaseProto":
        if self.min_level is not None and self.max_level is not None and self.min_level > self.max_level:
            raise ValueError("min_level non puo' superare max_level")
        return self

    @field_validator("affects")
    @classmethod
    def _max_affects(cls, value: dict[str, int]) -> dict[str, int]:
        if len(value) > balance.objects.max_affects:
            raise ValueError(f"al massimo {balance.objects.max_affects} affects")
        return value


class LightProto(ObjectBaseProto):
    object_type: Literal["LIGHT"]
    hours: int = -1
    """value[2]: ore di luce; 0 = spenta, negativo = eterna."""


class ScrollProto(ObjectBaseProto):
    object_type: Literal["SCROLL", "POTION"]
    level: int = 1
    spells: Annotated[list[str], Field(max_length=3)] = []
    """value[1..3]: fino a tre incantesimi mescolati."""


class WandProto(ObjectBaseProto):
    object_type: Literal["WAND", "STAFF"]
    level: int = 1
    max_charges: int = 1
    charges: int = 1
    spell: Optional[str] = None


class WeaponProto(ObjectBaseProto):
    object_type: Literal["WEAPON"]
    dice_count: int = 1
    """value[1]."""
    die_size: int = 4
    """value[2]."""
    weapon_type: int = 3
    """value[3]: 2 whip, 3 slash (taglio), 6 crush, 7 pound (contundente), 11 pierce (perforante)."""
    break_chance: int = Field(default=0, ge=0, le=100)
    """value[0]: probabilita' percentuale che l'arma si spezzi quando viene lanciata (`throw`)."""


class FireWeaponProto(ObjectBaseProto):
    """Arco o balestra: si impugna, si carica con `load` e si usa con `fire`/`shoot`."""

    object_type: Literal["FIREWEAPON"]
    strength: int = 0
    """value[0]: la Forza che serve per tenderla."""
    range_bonus: int = 0
    """value[2]: stanze di portata in piu' per i proiettili che spara."""
    ammo_type: int = 0
    """value[3]: il tipo di proiettile; deve coincidere con `ammo_type` del proiettile (`MISSILE`)."""


class MissileProto(ObjectBaseProto):
    """Freccia o dardo: si carica nell'arma da lancio con `load`."""

    object_type: Literal["MISSILE"]
    break_chance: int = 0
    """value[0]: probabilita' percentuale che si spezzi dopo il tiro."""
    dice_count: int = 1
    """value[1]."""
    die_size: int = 4
    """value[2]."""
    ammo_type: int = 0
    """value[3]: il tipo di arma da lancio in cui si carica."""


class ArmorProto(ObjectBaseProto):
    object_type: Literal["ARMOR"]
    armor_class: int = 0
    """value[0]: positivo migliora la CA, negativo = armatura maledetta."""
    max_armor_class: Optional[int] = None
    """value[1]: CA massima dell'armatura (nuova o riparata); `None` = non indicata. Dichiarata: il gioco non ripara ancora."""
    decay_percent: int = Field(default=0, ge=0, le=100)
    """value[2]: percentuale di deperimento (CA persa in riparazione). Dichiarata: il gioco non ripara ancora."""


class ContainerProto(ObjectBaseProto):
    object_type: Literal["CONTAINER"]
    max_weight: int = 0
    container_flags: list[ContainerFlag] = []
    key_vnum: Optional[int] = None
    """value[2]: vnum della chiave; `None` (-1) = non si chiude a chiave."""
    corpse: bool = False
    """value[3]: un cadavere; di quelli si prende un solo corpo alla volta."""


class DrinkConProto(ObjectBaseProto):
    object_type: Literal["DRINKCON"]
    capacity: int = 0
    units: int = 0
    liquid: Liquid = "water"
    poisoned: bool = False
    permanent: bool = False
    """`DRINK_PERM` (value[3]): bere non la svuota."""


class FoodProto(ObjectBaseProto):
    object_type: Literal["FOOD"]
    hours: int = 0
    """value[0]: ore di sazieta'."""
    poisoned: bool = False


class MountFoodProto(ObjectBaseProto):
    """Cibo per cavalcature personali (`cavalcatura nutri`): i suoi `affects` valgono per `hours` ore di gioco."""

    object_type: Literal["MOUNT_FOOD"]
    hours: int = Field(default=24, ge=1)


class MoneyProto(ObjectBaseProto):
    object_type: Literal["MONEY"]
    gold: int = 0


class KeyProto(ObjectBaseProto):
    object_type: Literal["KEY"]
    key_type: int = 0
    """value[0]: deve coincidere con il tipo di serratura della porta."""


class AudioProto(ObjectBaseProto):
    object_type: Literal["AUDIO"]
    frequency: int = 0
    """value[0]: ogni quanto fa rumore (multiplo di 15, 0 = mai); il rumore e' `action_description`."""


TrapTrigger = Literal["MOVE", "OBJECT", "ROOM", "NORTH", "EAST", "SOUTH", "WEST", "UP", "DOWN"]
"""`MOVE` scatta passando (nelle direzioni indicate), `OBJECT` prendendo l'oggetto o dal contenitore
che la contiene, `ROOM` colpisce tutti i presenti e non solo chi l'ha fatta scattare."""
TrapDamage = Literal["sleep", "teleport", "poison", "fire", "cold", "acid", "energy", "blunt", "pierce", "slash"]
"""`TRAP_DAM_*`."""


class TrapProto(ObjectBaseProto):
    object_type: Literal["TRAP"]
    triggers: list[TrapTrigger] = []
    """value[0]: `TRAP_EFF_*`."""
    damage: TrapDamage = "pierce"
    """value[1]: il tipo di danno o di effetto."""
    level: int = 1
    """value[2]: il livello; i danni fisici tolgono `3 * level` punti ferita."""
    charges: int = 1
    """value[3]: quante volte puo' scattare ancora (lo stato dell'istanza, se c'e', la scala)."""


class BoardProto(ObjectBaseProto):
    """Bacheca: i messaggi stanno nel DB, uno stesso `board_id` e' la stessa bacheca ovunque."""

    object_type: Literal["BOARD"]
    board_id: str = ""
    """Identificatore della bacheca (vuoto: il vnum dell'oggetto)."""
    min_read_level: int = 0
    """Livello minimo per leggere (`min_read_level[]`: 0 per tutti, 51 per gli immortali)."""
    min_write_level: int = 1
    min_remove_level: int = Field(default_factory=lambda: balance.levels.low_immortal)
    """Livello minimo per cancellare un messaggio; di serie quello dei primi immortali (`balance.levels.low_immortal`)."""
    max_messages: int = Field(default=99, gt=0)
    """`MAX_MSGS`."""
    max_length: int = Field(default=2048, gt=0)
    """Lunghezza massima di un messaggio, in caratteri."""


class PortalProto(ObjectBaseProto):
    """Portale magico (`PORTALE`): `enter <portale>` porta alla stanza `destination`."""

    object_type: Literal["PORTAL"]
    duration: int = Field(default=-1, ge=-1)
    """value[0]: ore-mud prima che scompaia; -1 = resta."""
    destination: Optional[int] = None
    """value[1]: vnum della stanza di destinazione."""


class BookProto(ObjectBaseProto):
    object_type: Literal["BOOK"]
    language: str = "common"
    """value[0]: la lingua del libro (dichiarata, senza comportamento)."""


class CorpseProto(ObjectBaseProto):
    """Cadavere come tipo dell'oggetto (`CADAVERE`: corpo, scheletro, resti)."""

    object_type: Literal["CORPSE"]
    souls: int = Field(default=0, ge=0)
    """value[0]: anime contenute (dichiarate, senza comportamento)."""


class OintmentProto(ObjectBaseProto):
    """Unguento (`UNGUENTO`): dichiarato, senza comportamento."""

    object_type: Literal["OINTMENT"]
    level: int = 1
    max_uses: int = 1
    uses: int = 1
    spell: Optional[str] = None


class AlchemyProto(ObjectBaseProto):
    """Composto alchemico: dichiarato, senza comportamento."""

    object_type: Literal["ALCHEMY"]
    applies_to: int = 0
    """value[0]: a cosa si applica (arma, arma magica, scudo, scudo magico, tutti)."""
    duration: int = 0
    effect: int = 0


class GenericProto(ObjectBaseProto):
    """Tipi senza valori, o il cui comportamento non e' ancora implementato (es. `BOARD`)."""

    object_type: Literal[
        "TREASURE", "WORN", "OTHER", "TRASH",
        "NOTE", "PEN", "BOAT", "TREE", "ROCK", "FOUNTAIN",
        "LIFESAVER", "FURNISHING", "PRECIOUS", "RAW_MATERIAL", "PROCESSED_MATERIAL", "CRAFTED", "MERCHANT",
    ]  # fmt: skip


ObjectProto = Annotated[
    LightProto
    | ScrollProto
    | WandProto
    | WeaponProto
    | FireWeaponProto
    | MissileProto
    | ArmorProto
    | ContainerProto
    | DrinkConProto
    | FoodProto
    | MountFoodProto
    | MoneyProto
    | KeyProto
    | AudioProto
    | TrapProto
    | BoardProto
    | PortalProto
    | BookProto
    | CorpseProto
    | OintmentProto
    | AlchemyProto
    | GenericProto,
    Field(discriminator="object_type"),
]


class LoaderObjectsFile(BaseModel):
    area: Optional[AreaName] = None
    objects: list[ObjectProto] = []
