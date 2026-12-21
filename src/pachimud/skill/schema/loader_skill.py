from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pachimud.character.enums import PositionName
from pachimud.character.race.kinds import Kind, is_kind
from pachimud.skill.expr import variables

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

Target = Literal[
    "CHAR_ROOM", "CHAR_WORLD", "FIGHT_VICT", "FIGHT_SELF", "SELF_ONLY", "SELF_NONO", "IGNORE", "OBJ_INV", "OBJ_ROOM", "OBJ_EQUIP", "OBJ_WORLD"
]
"""I bersagli che `skill/casting.py` sa leggere (`targets` di una magia)."""

STEP_FIELDS: dict[str, tuple[str, ...]] = {
    "damage": ("amount",), "message": ("key",), "position": ("position",), "wait": ("pulses",), "learn": ("cap",), "mana": ("amount",),
    "affect": ("name", "duration"), "update_pos": (),
}
"""Il passo d'azione -> i campi che vuole."""


class ActionCheck(BaseModel):
    """Un controllo prima del tiro: se la formula `if` vale vero chi agisce riceve `say` e l'azione si ferma."""

    if_: str = Field(alias="if")
    """Formula (`skill/expr.py`) sui fatti dell'azione: `victim_mounted or attackers > 3`."""
    say: str
    """Chiave del testo per chi agisce (`fight.skill.no_space`, o `skill:<id>.<chiave>`); riceve `{target}`, il nome della vittima."""


class ActionStep(BaseModel):
    """Un passo dell'esito, nella forma degli `effects` (`{type: ..., ...}`), eseguito se `if` manca o vale vero."""

    type: Literal["damage", "message", "position", "wait", "learn", "mana", "affect", "update_pos"]
    """`damage` (un colpo di chi agisce, anche 0: fa iniziare il combattimento), `message` (testi a chi agisce, vittima e stanza),
    `position` (cambia la posizione), `wait` (attesa in pulse), `learn` (si impara dall'errore), `mana` (lo spende, mai sotto zero),
    `affect` (un effetto senza modificatori, solo nome e durata), `update_pos` (la posizione segue i punti ferita)."""
    if_: Optional[str] = Field(default=None, alias="if")
    """Formula: il passo si esegue solo se vale vero (`victim_alive`)."""
    who: Literal["actor", "victim"] = "actor"
    """`position`, `wait`, `mana`, `affect`, `update_pos`: a chi (default chi agisce)."""
    amount: Optional[str | int] = None
    """`damage`: i punti ferita, una formula (`level // 2`); `mana`: il mana speso."""
    to_hit: bool = False
    """`damage`: prima si tira per colpire (come `to_hit` degli `effects`): se manca il danno e' 0."""
    key: Optional[str] = None
    """`message`: i testi `player.<key>`, `target.<key>` e `room.<key>` della skill (quelli che ci sono)."""
    position: Optional[PositionName] = None
    """`position`: la posizione nuova (`SITTING`)."""
    pulses: Optional[str | int] = None
    """`wait`: i pulse di attesa, una formula (`pulse * 2`: due round)."""
    cap: Optional[int] = Field(default=None, ge=1, le=100)
    """`learn`: fin dove si impara sbagliando (`learn_from_mistake`)."""
    name: Optional[str] = None
    """`affect`: il nome dell'effetto (`BERSERK`), quello di `is_affected` e del fatto `affected_<nome>`."""
    duration: Optional[str | int] = None
    """`affect`: la durata in tick, una formula."""

    @model_validator(mode="after")
    def _needs_its_field(self) -> "ActionStep":
        """Ogni tipo di passo vuole i suoi campi."""
        for name in STEP_FIELDS[self.type]:
            if getattr(self, name) is None:
                raise ValueError(f"un passo '{self.type}' vuole '{name}'")
        return self


class SkillAction(BaseModel):
    """L'abilita' come comando d'azione: la esegue un comando `type: skill` di `commands/*.yaml`. Il
    bersaglio e' la creatura nominata o, senza parola, chi combatte con chi agisce."""

    peaceful: bool = False
    """Vero: prima di tutto rifiuta nelle stanze `PEACEFUL` (`check_peaceful`, testo `fight.skill.peaceful`; anche gli immortali)."""
    ability: Optional[str] = None
    """La capacita' di classe richiesta (`abilities:` delle classi); un mob non la ha. Assente: chiunque."""
    no_target: str = "fight.skill.no_target"
    """Il testo se non c'e' bersaglio (nessuna parola e nessun combattimento)."""
    self_target: Optional[str] = "fight.skill.self"
    """Il testo se il bersaglio e' chi agisce, subito dopo averlo trovato; `null`: nessun controllo qui (lo fa un `checks` col fatto
    `self`, nell'ordine voluto)."""
    checks: list[ActionCheck] = []
    """I controlli, in ordine: il primo vero rifiuta."""
    before: list[ActionStep] = []
    """I passi dopo i controlli e prima del tiro (es. il messaggio dello slancio)."""
    roll: str | int
    """Il tiro (formula): l'azione fallisce se supera la percentuale imparata (al massimo 100)."""
    success: list[ActionStep] = []
    failure: list[ActionStep] = []


class Conjure(BaseModel):
    """Cosa evoca una magia con handler: il mob e, se serve, l'oggetto da sacrificare."""

    model_config = ConfigDict(extra="forbid")
    mob: int
    """Vnum del mob evocato."""
    item: Optional[int] = None
    """Vnum dell'oggetto da tenere in mano e sacrificare (le pietre di `conjure elemental`)."""


class CreatureFilter(BaseModel):
    """Su quali creature vale una magia: una categoria, un elenco di razze o, senza ne' l'una ne' l'altro, tutte."""

    model_config = ConfigDict(extra="forbid")
    kind: Optional[Kind] = None
    """Una categoria di creature: e' della categoria chi ha una razza che la elenca in `kinds:`."""
    races: Optional[list[str]] = None
    """Gli id delle razze, per cio' che non e' una categoria."""

    @model_validator(mode="after")
    def _one_known_filter(self) -> "CreatureFilter":
        """`kind` e `races` si escludono."""
        if self.kind is not None and self.races is not None:
            raise ValueError("'kind' e 'races' non vanno insieme")
        return self

    def matches(self, creature: Creature) -> bool:
        """Vero se `creature` e' fra quelle ammesse."""
        if self.kind is not None:
            return is_kind(creature, self.kind)
        return self.races is None or (creature.race_id or "").lower() in self.races


class Growth(CreatureFilter):
    """I parametri dell'handler `growth`; l'effetto messo sul bersaglio e' quello di `affects:`."""

    duration: str | int = 12
    """La durata in tick, una formula su `level` (il livello della magia)."""
    checks: list[Literal["kind", "indoors", "already", "strong", "pc"]] = ["kind", "indoors", "already", "strong", "pc"]
    """I rifiuti, nell'ordine in cui si provano; ognuno ha il suo testo in `messages`."""
    doubles_level: bool = False
    """Vero: raddoppia anche il livello del bersaglio, per sempre."""

    @model_validator(mode="after")
    def _duration_uses_level(self) -> "Growth":
        """La formula di `duration` si legge e usa solo `level`."""
        if unknown := variables(self.duration) - {"level"}:
            raise ValueError(f"'duration' puo' usare solo level, non {', '.join(sorted(unknown))}")
        return self


class Dispel(CreatureFilter):
    """I parametri dell'handler `dispel`: chi si puo' scacciare e da quale lato."""

    against: Literal["evil", "good"]
    """L'allineamento che la magia scaccia: chi lancia stando da quel lato colpisce se' stesso."""
    max_exp: Optional[int] = None
    """Il tetto all'esperienza di chi scaccia un mob (meta' di quella del mob); assente = nessun tetto."""
    resist_damage: int = 0
    """Il danno a chi supera il tiro salvezza, coi testi `resist.*`; 0 = non succede nulla."""


class Dispellable(BaseModel):
    """Come `dispel magic` toglie gli effetti di una magia. I testi sono `messages.dispelled` (al bersaglio; se manca, `wear_off`)
    e, se c'e', `messages."dispelled.room"` (alla stanza)."""

    model_config = ConfigDict(extra="forbid")
    always: bool = False
    """Vero: li toglie senza tiro salvezza."""
    angers: bool = False
    """Vero: un mob che li ha e non sta combattendo attacca chi prova a dissolverli."""


class LoaderSkill(BaseModel):
    """Un incantesimo o un'abilita', in `skills/*.yaml`: i dati."""

    skill_id: str
    kind: Literal["spell", "skill"] = "spell"
    disabled: Optional[bool] = False
    item_types: Optional[list[Literal["potion", "scroll", "wand", "staff", "ointment"]]] = None
    """In quali oggetti puo' stare la magia (tabella `Spell`); assente = nessun vincolo, `[]` = in nessuno."""
    name: str
    description: str = ""
    levels: dict[str, int] = {}
    """Livello minimo per classe; una classe assente non lo impara."""
    mana: int = 0
    """Mana consumato (`min_usesmana`)."""
    beats: int = 0
    """Pulse di attesa dopo l'uso (`beats`)."""
    fail: int = 0
    """Probabilita' di fallire in piu' in combattimento (`spellfail`: intero se ci sono attaccanti, meta' se si combatte)."""
    min_position: str = "STANDING"
    """Posizione minima (`minimum_position`)."""
    targets: list[Target] = []
    """Bersagli ammessi (`Target`: `CHAR_ROOM`, `FIGHT_VICT`, `OBJ_INV`, `SELF_ONLY`, ...)."""
    violent: bool = False
    """Un atto ostile (`TAR_VIOLENT`)."""
    max_learn: int = 95
    """Percentuale massima che si raggiunge praticando (il 95)."""
    saving: Optional[str] = None
    """Tiro salvezza del bersaglio (`para`, `rod`, `petri`, `breath`, `spell`)."""
    element: Optional[str] = None
    """Il tipo di danno (`fire`, `elec`, `cold`, `energy`, `acid`, `poison`, `blunt`, `pierce`, `slash`): conta per le
    resistenze (`fight/immunity.py`)."""
    effects: list[dict[str, Any]] = []
    """Effetti dichiarativi (danno, cura, effetto temporaneo...): dati per quando l'incantesimo si potra' lanciare."""
    messages: dict[str, str | dict[str, str]] = {}
    """Testi della magia o abilita', per chiave (`hit.you`, `hit.victim`, `hit.room`, `miss.*`, `kill.*`, `target`, `caster`,
    `heal`, `wear_off`...): una stringa per tutte le lingue o `{lingua: testo}`. Si usano con la chiave `skill:<id>.<chiave>`."""
    handler: Optional[str] = None
    """`pacchetto.modulo:funzione` Python che esegue l'effetto, per cio' che i dati non bastano a descrivere."""
    affects: list[str] = []
    """Nomi degli effetti che l'`handler` mette da se' (non descritti in `effects`): servono per i messaggi di fine e il `look`."""
    object_handler: Optional[str] = None
    """Come `handler`, per una magia lanciata su un oggetto (o, con `OBJ_WORLD`, su una parola): `(skill, caster, oggetto o
    parola, livello)`."""
    conjures: dict[str, Conjure] = {}
    """I mob che evoca un `handler` di evocazione: per la parola scritta dopo il nome (`fire`, `water`... di `conjure elemental`), o
    `default` se la magia ne evoca uno solo (`golem`, `animate dead`)."""
    creates: Optional[int] = None
    """Vnum dell'oggetto che l'abilita' fa avere (`find food`, che serve anche a `carve`, e `find water`)."""
    action: Optional[SkillAction] = None
    """L'abilita' come comando d'azione (`skill/actions.py`): controlli, tiro, passi di riuscita e di fallimento."""
    params: dict[str, int] = {}
    """I numeri che l'`handler` (o l'`object_handler`) legge da `skill.params`: costi, dadi, soglie. I nomi li decide l'handler."""
    escape: bool = False
    """Vero: la magia porta altrove chi la lancia o il bersaglio (teletrasporti, richiami, portali, evocazioni); le giostre la vietano."""
    dispellable: bool | Dispellable = False
    """Vero (o le sue opzioni): `dispel magic` toglie gli effetti che questa magia mette."""
    appraise: Optional[CreatureFilter] = None
    """Le creature che sa valutare l'handler `appraise` (`{}`: qualunque mostro)."""
    growth: Optional[Growth] = None
    """I parametri dell'handler `growth`."""
    dispel: Optional[Dispel] = None
    """I parametri dell'handler `dispel`."""

    @model_validator(mode="after")
    def _handler_has_its_params(self) -> "LoaderSkill":
        """Gli handler con parametri vogliono il loro blocco, e `growth` il nome dell'effetto."""
        if self.handler in ("appraise", "growth", "dispel") and getattr(self, self.handler) is None:
            raise ValueError(f"l'handler '{self.handler}' vuole il blocco '{self.handler}:'")
        if self.growth is not None and len(self.affects) != 1:
            raise ValueError("'growth' vuole un solo effetto in 'affects:'")
        if self.dispellable is not False and not self.affect_names():
            raise ValueError("'dispellable' vuole almeno un effetto, in 'affects:' o fra gli 'effects' di tipo affect")
        return self

    def param(self, key: str) -> int:
        """Il numero `key` del blocco `params:`; se manca, `KeyError` col nome dell'abilita' (l'handler non ha un valore di serie)."""
        if key not in self.params:
            raise KeyError(f"{self.skill_id}: manca params.{key} nel file dell'abilita'")
        return self.params[key]

    def affect_names(self) -> list[str]:
        """Gli effetti che la magia mette: quelli dichiarati in `affects` e quelli dei suoi `effects` di tipo `affect`."""
        named = [str(e["name"]) for e in self.effects if e.get("type") == "affect" and e.get("name")]
        return list(dict.fromkeys([*self.affects, *named]))

    def title(self, lang: str | None = None, default: str = "en") -> str:
        """Il nome da mostrare nella lingua `lang` (`messages.name`), poi `name`; `name` resta quello che si digita."""
        return self.message("name", lang, default) or self.name

    def names(self) -> list[str]:
        """Tutti i nomi con cui si chiama la magia: `name` e quelli di `messages.name` in ogni lingua, minuscoli."""
        texts = self.messages.get("name")
        values = [texts] if isinstance(texts, str) else list((texts or {}).values())
        return [n.lower() for n in dict.fromkeys([self.name, *values])]

    def message(self, key: str, lang: str | None = None, default: str = "en") -> str | None:
        """Il testo `key` nella lingua `lang` (poi in `default`, poi in una qualsiasi); `None` se la voce non c'e'."""
        text = self.messages.get(key)
        if text is None or isinstance(text, str):
            return text
        return text.get(lang or "") or text.get(default) or next(iter(text.values()), None)
