from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator


class ClassTitle(BaseModel):
    """Titolo di un livello: maschile e femminile."""

    male: str
    female: str


class HpGain(BaseModel):
    """Punti ferita guadagnati a ogni livello: sotto `until_level` un tiro di
    `dice` = (n, m), cioe' `number(n, m)`; da `until_level` in su `flat_after`. Si aggiunge il bonus di Costituzione
    (al massimo `con_bonus_cap`, `None` = intero) e il totale si divide per il numero di classi del personaggio."""

    dice: tuple[int, int]
    until_level: int
    flat_after: int
    con_bonus_cap: Optional[int] = None


class LevelLoss(BaseModel):
    """Punti ferita persi quando si scende di un livello in questa classe."""

    below: int
    low: int
    high: int
    minimum: int


class ClassMana(BaseModel):
    """Per ogni classe `base` + `per_level` * (livello // `level_divisor`); la somma si
    divide per il numero di classi. `only_class_cap`: se e' l'unica classe, il massimo e' questo (barbaro: 100)."""

    base: int = 0
    per_level: int = 0
    level_divisor: int = 1
    only_class_cap: Optional[int] = None


class StartHp(BaseModel):
    """Punti ferita di partenza: `10` + un tiro di `dice` + `bonus`, diviso per le classi."""

    dice: tuple[int, int]
    bonus: int = 0
    group: Optional[str] = None
    """Le classi dello stesso gruppo tirano il dado una volta sola."""


class ClassAttacks(BaseModel):
    """Attacchi in piu' per round: `per_level` per livello nella classe, fino a `max_level`.
    Fra le classi di un personaggio conta quella che ne da' di piu'; una classe `unarmed` (il monaco) solo se nessun'altra ne da', e con
    un'arma impugnata si torna a un attacco."""

    per_level: float
    max_level: Optional[int] = None
    unarmed: bool = False


class FaithConvert(BaseModel):
    """Dopo uno spostamento d'allineamento chi esce dalla via cambia classe: oltre `beyond` in valore
    assoluto (druido -> chierico oltre 600) o sotto `below` (paladino -> guerriero sotto 350). Testo `fight.align.excommunicated.<classe>`."""

    to: str
    beyond: Optional[int] = None
    below: Optional[int] = None

    @model_validator(mode="after")
    def _one_limit(self) -> "FaithConvert":
        """Uno solo fra `beyond` e `below`."""
        if (self.beyond is None) == (self.below is None):
            raise ValueError("convert vuole uno solo fra 'beyond' e 'below'")
        return self


class ClassFaith(BaseModel):
    """La via della classe: uccidere sposta l'allineamento e chi devia e' avvisato (`fight.align.stray` e un
    testo `fight.align.step<n>` per ogni soglia passata); la terza soglia toglie un livello nella classe."""

    keep: Literal["neutral", "extreme"]
    """`neutral`: deviare e' allontanarsi da 0 (il valore assoluto cresce, si passano le soglie verso l'alto: druido); `extreme`:
    avvicinarsi a 0 (si passano le soglie verso il basso: paladino, ranger)."""
    steps: list[int] = Field(max_length=3)
    """Le soglie del valore assoluto dell'allineamento dopo lo spostamento."""
    convert: Optional[FaithConvert] = None


class LoaderClass(BaseModel):
    """Una classe: `index` e' il suo `*_LEVEL_IND` (il bit multiclasse e' `1 << index`)."""

    class_id: str = ""
    disabled: Optional[bool] = False
    index: Optional[int] = None
    abbreviation: str = ""
    name: str = ""
    description: str = ""
    attrs_priority: list[str] = []
    """Ordine in cui si assegnano i punteggi tirati alla creazione (un default)."""
    exp_per_level: list[int] = []
    """Esperienza totale per raggiungere il livello (indice = livello)."""
    titles: list[ClassTitle] = []
    """Titolo per livello (indice = livello)."""
    thac0: list[int] = []
    """Piu' basso e' meglio."""
    hp_gain: Optional[HpGain] = None
    level_loss: Optional[LevelLoss] = None
    start_hp: Optional[StartHp] = None
    mana: Optional[ClassMana] = None
    magic_order: Optional[int] = None
    """Priorita' della classe: fra le classi di un personaggio conta la tabella dei tiri salvezza di quella col
    numero piu' basso (`None`: per ultima)."""
    cast_order: Optional[int] = None
    """Posizione per il livello di lancio (`cast_level`): vince la classe col numero piu' basso fra quelle
    che si hanno. `None`: come `magic_order`."""
    abilities: list[str] = []
    """Capacita' della classe, nomi liberi che il codice controlla con `has_ability`: `ABILITIES` di `character/classes/abilities.py` (le
    abilita' del motore, elencate in docs/estendere.md; `validate` segnala un nome sconosciuto). Si cambiano con `+abilities`/`-abilities`
    in una classe con `extends`."""
    attacks: Optional[ClassAttacks] = None
    """Attacchi in piu' per round secondo il livello (guerrieri 0.05 fino al 30, monaco 1/16 a mani nude)."""
    to_hit_bonus: Optional[Literal["always", "bare_hands"]] = None
    """Il bonus al colpire "equivalente" contro le immunita' alle armi (`tables/progression.yaml`, `to_hit_bonus.<classe>`): sempre
    (barbaro) o solo a mani nude (monaco). Senza: a mani nude vale la fascia `other` al livello piu' alto."""
    hold_immune_level: Optional[int] = None
    """Da questo livello nella classe `haste` e `slow` non hanno effetto (il monaco dall'11)."""
    affects: list[str] = []
    """Effetti sempre attivi per chi ha la classe (es. il paladino `DETECT_EVIL`, `PROTECT_EVIL`)."""
    affects_min_alignment: Optional[int] = None
    """Gli `affects` valgono solo con l'allineamento almeno questo (paladino 350)."""
    faith: Optional[ClassFaith] = None
    """La via dell'allineamento della classe: avvisi, livello perso e cambio di classe (druido, paladino, ranger)."""
    outdoors_only: list[str] = []
    """Le abilita' che la classe usa solo all'aperto (`sneak`, `hide`: ranger e barbaro)."""
    hunt_multiplier: int = 1
    """Moltiplica la distanza di `hunt`/`track` (ranger 3, ladro 2; con piu' classi si moltiplicano)."""
    tan_bonus: int = 0
    """CA in piu' sul bonus degli oggetti conciati con `tan` (ranger 1)."""
    poses: Optional[str] = None
    """La colonna di `tables/poses.yaml` con cui la classe fa `pose` (`mage`, `cleric`, `thief`, `warrior`); senza, nessuna posa."""
    spell_column: Optional[int] = None
    """Posizione della classe fra le colonne di `allspells` (`None`: nessuna colonna); l'intestazione e' `abbreviation`."""
    letters: str = ""
    """Le lettere con cui `advance` indica la classe (guerriero `wf`); a parita' vince la classe con `index` piu' basso."""
    psi_strength_die: int = 4
    """Le facce del dado di Forza di `psi strength` lanciato da questa classe (guerriero e barbaro 8; chierico, ladro, psionico 6)."""
    poverty_below: Optional[int] = None
    """Fino a questo livello (escluso) chi ha la classe non puo' avere ricchezze in banca (`bank`: i voti del monaco, 40)."""
    rent_max_items: Optional[int] = None
    """Quanti oggetti al massimo la locanda custodisce a chi ha la classe (monaco 20)."""
    memorize_refusal: Optional[str] = None
    """Se la classe non ha la capacita' `memorize`: chiave di `commands.memorize.errors.*` con cui `memorize` rifiuta
    (`fight`, `steal`, `meditate`, `not_your_way`; default `not_your_way`)."""
    pure_move_bonus: int = 0
    """Movimento in piu' a chi ha solo questa classe (`move_limit`: barbaro +45)."""
    variant: Optional[str] = None
    """Id di una classe alternativa che si puo' scegliere al suo posto alla creazione (mago -> stregone)."""
    start_alignment: Optional[int] = None
    """Allineamento di partenza (1000 per ranger e paladino)."""
    races: dict[str, int] = {}
    """Le razze che ammettono questa classe, `{id razza: livello massimo}` (0 = non ammessa), come `class_max_level` della razza ma scritto qui:
    la classe di un pacchetto non riscrive i file di razza. Il jolly `"*"` vale per le razze non elencate. Una voce gia' presente nella razza
    (`class_max_level[<classe>]`) vince; una razza senza `class_max_level` (nessun limite) non si tocca (`character/classes/overlay.py`)."""
    race_choices: dict[str, list[list[str]]] = {}
    """Combinazioni di classi da aggiungere a `class_choices` di una razza (`{id razza o "*": [[warrior, bardo], [bardo]]}`); solo alle razze che hanno gia' `class_choices`."""
    skills: dict[str, int] = {}
    """Le skill e le magie che la classe impara, `{id skill: livello}`: come `levels: {<classe>: livello}` nel file della skill, senza toccarlo (vince il file della skill)."""
    saving_throws: dict[str, list[int]] = {}
    """Per tipo (`para`, `rod`, `petri`, `breath`, `spell`): il tiro salvezza a ogni livello (piu' basso e' meglio)."""
