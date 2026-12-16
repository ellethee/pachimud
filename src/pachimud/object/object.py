from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar, cast

from pachimud.object.schema.loader_object import (
    ContainerProto, FoodProto, GenericProto, LightProto, MoneyProto, ObjectBaseProto, ObjectProto, ScrollProto,
)
from pachimud.zone.room.schema.loader_room import ExtraDescriptionProto
from pachimud.zone.room.flag_helpers import canonical_flag

ProtoT = TypeVar("ProtoT", bound=ObjectBaseProto)
"""Un tipo di prototipo (`TrapProto`...), per `Object.proto_as`."""


@dataclass(slots=True, eq=False, weakref_slot=True)
class Object:
    """Un oggetto in gioco: l'istanza di un prototipo (`ObjectProto`, condiviso e di sola lettura).

    Il prototipo dice cos'e' (parole chiave, tipo, valori); l'istanza tiene solo cio' che cambia.
    Il formato salvato nell'inventario dei giocatori e' `{vnum, overrides, state, contents, ...}`.
    `eq=False`: due oggetti uguali non sono lo stesso oggetto, il confronto resta per identita'."""

    proto: ObjectProto
    instance_id: int = 0
    overrides: dict[str, Any] = field(default_factory=dict)
    """Campi del prototipo cambiati su questa istanza (oggetti unici, es. `short_description`, `weight`)."""
    state: dict[str, Any] = field(default_factory=dict)
    trigger_vars: dict[str, str] = field(default_factory=dict)
    """Variabili di stato dei trigger (`mpset`), solo in memoria (non salvate con l'oggetto)."""
    """Stato variabile (es. `hours` rimaste a una torcia, `charges` di una bacchetta)."""
    contents: list["Object"] = field(default_factory=list)
    """Oggetti contenuti (solo per i contenitori)."""

    def proto_as(self, kind: type[ProtoT]) -> ProtoT:
        """Il prototipo come `kind` (`TrapProto`, `BoardProto`...), per i tipi: serve a chi sa gia' di che oggetto si tratta
        (`is_trap`, la bacheca di `board`). Non controlla nulla a runtime: i campi che non ci sono danno `AttributeError`."""
        return cast(ProtoT, self.proto)

    def _get(self, name: str) -> Any:
        """Valore di `name`: l'override dell'istanza se c'e', altrimenti quello del prototipo."""
        return self.overrides.get(name, getattr(self.proto, name))

    @property
    def vnum(self) -> int:
        """Vnum del prototipo."""
        return self.proto.vnum

    @property
    def keywords(self) -> str:
        """Parole chiave dell'oggetto: quelle dell'istanza o, altrimenti, del prototipo."""
        return self._get("keywords")

    @property
    def short_description(self) -> str:
        """Descrizione breve: quella dell'istanza o, altrimenti, del prototipo."""
        return self._get("short_description")

    @property
    def long_description(self) -> str:
        """Descrizione lunga (a terra): quella dell'istanza o, altrimenti, del prototipo."""
        return self._get("long_description")

    @property
    def cost(self) -> int:
        """Costo: quello dell'istanza o, altrimenti, del prototipo."""
        return self._get("cost")

    @property
    def weight(self) -> int:
        """Peso proprio piu' quello di tutto cio' che contiene, salvo `NO_WEIGHT`."""
        return self._get("weight") + (0 if self.no_weight else sum(o.weight for o in self.contents))

    @property
    def no_weight(self) -> bool:
        """Contenitore magico: il contenuto non pesa."""
        return self._container_flag("NO_WEIGHT")

    @property
    def armor_class(self) -> int:
        """Valore di CA di un'armatura (`value[0]`), con l'eventuale usura dell'istanza."""
        return self._get("armor_class")

    @property
    def weapon_dice(self) -> tuple[int, int]:
        """Dadi dell'arma (`value[1]`d`value[2]`), con l'eventuale usura dell'istanza (`state["wear"]`: facce perse)."""
        return self._get("dice_count"), max(0, self._get("die_size") - self.state.get("wear", 0))

    @property
    def is_trap(self) -> bool:
        """L'oggetto e' una trappola (`TRAP`)."""
        return self.proto.object_type == "TRAP"

    @property
    def charges(self) -> int:
        """Cariche rimaste a una trappola: lo stato dell'istanza, o altrimenti quelle del prototipo."""
        return self.state.get("charges", getattr(self.proto, "charges", 0))

    @property
    def is_corpse(self) -> bool:
        """Un contenitore marcato come cadavere."""
        return bool(getattr(self.proto, "corpse", False))

    @property
    def gold(self) -> int:
        """Monete di un oggetto `MONEY`: lo stato dell'istanza (mucchio posato da un giocatore) o il prototipo."""
        return self.state.get("gold", getattr(self.proto, "gold", 0))

    @property
    def is_drinkcon(self) -> bool:
        """L'oggetto e' un contenitore di liquidi (`DRINKCON`)."""
        return self.proto.object_type == "DRINKCON"

    @property
    def units(self) -> int:
        """Dosi di liquido rimaste in un `DRINKCON`: lo stato dell'istanza, o altrimenti quelle del prototipo."""
        return self.state.get("units", getattr(self.proto, "units", 0))

    @property
    def affects(self) -> dict[str, int]:
        """`APPLY_*` -> modificatore: quelli dell'istanza (incantata) o, altrimenti, del prototipo."""
        return self._get("affects")

    @property
    def liquid(self) -> str:
        """Il liquido di un `DRINKCON`: lo stato dell'istanza (dopo `pour`/`fill`), o altrimenti quello del prototipo."""
        return self.state.get("liquid", getattr(self.proto, "liquid", "water"))

    @property
    def is_poisoned(self) -> bool:
        """Liquido o cibo avvelenato: lo stato dell'istanza, o altrimenti il prototipo."""
        return self.state.get("poisoned", getattr(self.proto, "poisoned", False))

    @property
    def text(self) -> str:
        """Il testo scritto su una nota: lo stato dell'istanza, o altrimenti quello del prototipo."""
        return self.state.get("text") or getattr(self.proto, "action_description", None) or ""

    @property
    def is_board(self) -> bool:
        """L'oggetto e' una bacheca (`BOARD`)."""
        return self.proto.object_type == "BOARD"

    @property
    def owner(self) -> str | None:
        """Il proprietario di un oggetto personale o runato (nome minuscolo, `state["owner"]`); `None`: di nessuno in particolare."""
        return self.state.get("owner")

    @property
    def is_runed(self) -> bool:
        """Oggetto runato da un Immortale: di un solo giocatore, che e' anche `owner`."""
        return bool(self.state.get("runed"))

    @property
    def is_reforged(self) -> bool:
        """Oggetto riforgiato, versione potenziata di un oggetto normale: `state["reforged"]`."""
        return bool(self.state.get("reforged"))

    @property
    def is_treated(self) -> bool:
        """Trattato con un composto alchemico: `state["treated"]`. shortcut: solo il campo, i composti non sono implementati."""
        return bool(self.state.get("treated"))

    @property
    def can_take(self) -> bool:
        """L'oggetto si puo' raccogliere."""
        return "TAKE" in (f.upper() for f in self.proto.wear_flags)

    @property
    def extra_flags(self) -> list[str]:
        """I flag extra del prototipo piu' quelli aggiunti a questa istanza (es. `BLESS` da una magia), meno quelli tolti
        (`removed_flags`: es. `NODROP` dopo `remove curse`)."""
        removed = {f.upper() for f in self.state.get("removed_flags", [])}
        return [f for f in (*self.proto.extra_flags, *self.state.get("extra_flags", [])) if f.upper() not in removed]

    def has_extra(self, flag: str) -> bool:
        """L'oggetto ha il flag extra `flag` (nome canonico del catalogo: maiuscolo, con `_`; nei YAML vale anche `-`)."""

        return any(canonical_flag(f) == flag for f in self.extra_flags)

    @property
    def no_drop(self) -> bool:
        """Non si puo' posare (maledetto)."""
        return any(f.upper() in ("NODROP", "NO_DROP") for f in self.extra_flags)

    @property
    def is_container(self) -> bool:
        """L'oggetto e' un contenitore (`CONTAINER`)."""
        return self.proto.object_type == "CONTAINER"

    def _container_flag(self, flag: str) -> bool:
        return flag in getattr(self.proto, "container_flags", ())

    @property
    def is_closable(self) -> bool:
        """Contenitore con coperchio o porta (`CONT_CLOSEABLE`)."""
        return self._container_flag("CLOSEABLE")

    @property
    def is_pickproof(self) -> bool:
        """La serratura non si scassa (`CONT_PICKPROOF`)."""
        return self._container_flag("PICKPROOF")

    @property
    def is_closed(self) -> bool:
        """Chiuso adesso: lo stato dell'istanza, o altrimenti il flag `CLOSED` del prototipo."""
        return self.state.get("closed", self._container_flag("CLOSED"))

    @property
    def is_locked(self) -> bool:
        """Chiuso a chiave adesso: lo stato dell'istanza, o altrimenti il flag `LOCKED` del prototipo."""
        return self.state.get("locked", self._container_flag("LOCKED"))

    @property
    def key_vnum(self) -> int | None:
        """Vnum della chiave di un contenitore (`None`: non ha serratura)."""
        return getattr(self.proto, "key_vnum", None)

    @classmethod
    def from_proto(cls, proto: ObjectProto) -> "Object":
        """Crea l'oggetto dal prototipo; per un `PORTAL` ne copia destinazione e durata nello stato."""
        self = cls(proto=proto)
        if proto.object_type == "PORTAL":  # destinazione e durata del prototipo; `state` vince (portali creati da `portal`)
            if proto.destination is not None:
                self.state["portal_to"] = proto.destination
            if proto.duration > 0:
                self.state["decay"] = proto.duration
        return self

    def to_json(self) -> dict[str, Any]:
        """Formato salvato nell'inventario dei giocatori: `{vnum, overrides, state, contents}` (contenuto annidato)."""
        return {
            "vnum": self.vnum,
            "overrides": self.overrides,
            "state": self.state,
            "contents": [o.to_json() for o in self.contents],
        }

    @classmethod
    def from_json(cls, data: dict[str, Any], new_instance: Callable[[int], "Object"]) -> "Object":
        """Ricrea un oggetto da `to_json`; `new_instance(vnum)` ne crea l'istanza dal prototipo (ValueError se il vnum non
        esiste piu'). Un oggetto contenuto con vnum sconosciuto viene saltato."""
        if data["vnum"] == MONEY_VNUM:  # mucchio di monete posato da un giocatore: non ha un prototipo nelle zone
            return make_money(data["state"]["gold"], data["overrides"]["short_description"])
        if data["vnum"] == SCRAP_VNUM:  # resti di un oggetto distrutto: come i soldi, non hanno un prototipo nelle zone
            scrap = make_scrap_pile("", data["state"]["decay"])
            scrap.overrides = dict(data["overrides"])
            return scrap
        if data["vnum"] == CORPSE_VNUM:  # un cadavere raccolto: non ha un prototipo nelle zone, il contenuto si ricrea
            obj = make_corpse_object("", "", 0)
        elif data["vnum"] in CREATED:  # un oggetto creato da una magia: lo stato (ore) si rilegge sotto
            obj = CREATED[data["vnum"]]()
        else:
            obj = new_instance(data["vnum"])
        obj.overrides = dict(data.get("overrides") or {})
        obj.state = dict(data.get("state") or {})
        for entry in data.get("contents") or []:
            try:
                obj.contents.append(cls.from_json(entry, new_instance))
            except ValueError:
                continue
        return obj


MONEY_VNUM = 0
"""Vnum dei mucchi di monete creati da `make_money`: non esistono nei file delle zone."""


def make_money(amount: int, description: str) -> Object:
    """Un mucchio di monete d'oro da posare a terra; `description` e' il testo breve.
    Quantita' e testo stanno nell'istanza (`state`/`overrides`), cosi' si salvano come ogni altro oggetto."""
    proto = MoneyProto(
        vnum=MONEY_VNUM,
        keywords="coin coins monete moneta",
        short_description="monete d'oro",
        long_description="monete d'oro",
        object_type="MONEY",
        wear_flags=["TAKE"],
    )
    return Object(
        proto,
        overrides={"short_description": description, "long_description": description},
        state={"gold": amount},
    )


SCRAP_VNUM = 30
"""Vnum dei resti di un oggetto distrutto (il 30); non esiste nelle zone."""


def make_scrap_pile(item: str, decay: int) -> Object:
    """I resti di `item`: si possono raccogliere e marciscono dopo `decay` tick. Il testo sta nell'istanza
    (`overrides`), cosi' si salvano come ogni altro oggetto."""
    proto = GenericProto(
        vnum=SCRAP_VNUM,
        keywords="resti pezzi scrap scraps pile",
        short_description="i resti",
        long_description="i resti",
        object_type="TRASH",
        wear_flags=["TAKE"],  # i resti si raccolgono
    )
    return Object(
        proto,
        overrides={
            "short_description": f"i pezzi di {item}",
            "long_description": f"Ci sono i pezzi di {item} qui in terra.",
        },
        state={"decay": decay},
    )


CORPSE_VNUM = 10
"""Vnum del cadavere (il 10); non esiste nelle zone. Il nome del morto sta nell'istanza (`overrides`)."""


def make_corpse_object(name: str, keywords: str, decay: int) -> Object:
    """Il cadavere di `name`: un contenitore da prendere, che marcisce dopo `decay` tick. I testi
    stanno nell'istanza (`overrides`), cosi' si salvano come ogni altro oggetto."""
    proto = ContainerProto(
        vnum=CORPSE_VNUM, keywords="cadavere corpse", short_description="un cadavere", long_description="Un cadavere giace qui.",
        object_type="CONTAINER", wear_flags=["TAKE"], corpse=True, weight=100,
    )
    return Object(
        proto,
        overrides={
            "keywords": f"cadavere corpse {keywords or name}",
            "short_description": f"il cadavere di {name}",
            "long_description": f"Il cadavere di {name} giace qui.",
        },
        state={"decay": decay},
    )


MUSHROOM_VNUM = 11
BERRY_VNUM = 12
LIGHT_BALL_VNUM = 20
"""Gli oggetti creati dalle magie (`create food`, `goodberry`, `light`): non esistono nei file delle zone. Il 20 e' la palla di
luce; le ore (livello della magia) stanno nell'istanza (`state`)."""


def make_mushroom(level: int = 1) -> Object:
    """Il fungo magico di `create food`: `5 + level` ore di sazieta'."""
    proto = FoodProto(
        vnum=MUSHROOM_VNUM, keywords="mushroom fungo", short_description="un fungo magico",
        long_description="Un delizioso fungo magico giace qui.", object_type="FOOD", wear_flags=["TAKE", "HOLD"],
        weight=1, cost=10,
    )
    return Object(proto, state={"hours": 5 + level})


def make_goodberry() -> Object:
    """Il mirtillo di `goodberry`: 10 ore di sazieta' e, mangiato, una `cure serious wounds`."""
    proto = FoodProto(
        vnum=BERRY_VNUM, keywords="berry mirtillo", short_description="un grosso mirtillo",
        long_description="C'e' un delizioso mirtillo qui in terra.", object_type="FOOD", wear_flags=["TAKE", "HOLD"],
        weight=1, cost=10, extra_flags=["MAGIC"], affects={"EAT_SPELL:cure_serious": 1}, hours=10,
    )
    return Object(proto)


def make_light_ball(hours: int = -1) -> Object:
    """La palla di luce (oggetto 20) di `light` (`24 + level` ore) e `continual light` (eterna, `-1`)."""
    proto = LightProto(
        vnum=LIGHT_BALL_VNUM, keywords="ball light palla luce", short_description="una palla di luce",
        long_description="Una palla di luce fluttua qui.", object_type="LIGHT", wear_flags=["TAKE", "HOLD"], extra_flags=["GLOW"],
        hours=hours,
    )
    return Object(proto)


PORTAL_VNUM = 31
RECALL_SCROLL_VNUM = 32
"""Il portale (oggetto 31) di `portal` e la pergamena di ritorno di `succor` (qui un vnum basso per non
confondersi con le zone); non esistono nei file delle zone."""


def make_portal(to_room: int, to_room_name: str, ticks: int) -> Object:
    """Il portale magico verso la stanza `to_room`: ci si entra con `enter portal` e svanisce dopo `ticks` tick
    (`level / 5`). Non si raccoglie. La stanza e il tempo stanno nell'istanza (`state`)."""
    proto = GenericProto(
        vnum=PORTAL_VNUM, keywords="portal gate portale", short_description="un portale nebbioso",
        long_description="Un portale nebbioso fluttua qui, invitandoti a entrare, se osi!", object_type="TRASH", weight=1000,
        extra_descriptions=[ExtraDescriptionProto(
            keywords="portal gate portale", text=f"Attraverso la nebbia del portale riesci ad intravedere {to_room_name}")],
    )
    return Object(proto, state={"decay": ticks, "portal_to": to_room})


def make_recall_scroll() -> Object:
    """La pergamena di `succor` (oggetto 3052): letta, lancia `word of recall` (livello 12)."""
    proto = ScrollProto(
        vnum=RECALL_SCROLL_VNUM, keywords="pergamena ritorno scroll recall", short_description="una pergamena di ritorno",
        long_description="Una pergamena giace qui dimenticata", object_type="SCROLL", wear_flags=["TAKE", "HOLD"],
        extra_flags=["MAGIC"], level=12, spells=["word_of_recall"], cost=0,
        extra_descriptions=[ExtraDescriptionProto(keywords="pergamena scroll", text="C'e' scritto: Civitas Reverto!")],
    )
    return Object(proto)


MAIL_VNUM = 33
"""La lettera consegnata dalla posta, creata senza prototipo."""


def make_mail_letter(text: str) -> Object:
    """Un pezzo di posta: una nota col testo gia' scritto, che si legge con `read`/`look`."""
    proto = GenericProto(
        vnum=MAIL_VNUM, keywords="mail paper letter posta lettera", short_description="un pezzo di posta",
        long_description="Qualcuno ha lasciato qui un pezzo di posta.", object_type="NOTE", wear_flags=["TAKE", "HOLD"],
        weight=1, cost=30,
    )
    return Object(proto, state={"text": text})


CREATED = {MAIL_VNUM: lambda: make_mail_letter(""), MUSHROOM_VNUM: make_mushroom, BERRY_VNUM: make_goodberry, LIGHT_BALL_VNUM: make_light_ball,
           RECALL_SCROLL_VNUM: make_recall_scroll}
