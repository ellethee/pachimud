from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pachimud.character.enums import PositionName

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
    targets: list[str] = []
    """Bersagli ammessi (`TAR_*`: `CHAR_ROOM`, `FIGHT_VICT`, `OBJ_INV`, `SELF_ONLY`, ...)."""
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
