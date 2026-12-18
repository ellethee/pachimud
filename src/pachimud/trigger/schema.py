"""Lo schema YAML di un trigger (campo `triggers:` di mob, oggetti e stanze)."""

import re
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PrivateAttr, model_validator

from pachimud.config.balance import balance


def _num_to_str(value: Any) -> Any:
    """In YAML `argument: 50` e `carries: 90020` sono interi: si leggono come testo."""
    return str(value) if isinstance(value, int) and not isinstance(value, bool) else value


Text = Annotated[str, BeforeValidator(_num_to_str)]

TriggerType = Literal[
    "speech", "greet", "give", "random", "death", "fight", "hitprcnt", "act", "tell", "bribe", "all_greet", "entry", "command",
    "get", "drop", "wear", "enter", "exit", "init", "reset", "hour", "listen", "wield", "throw", "remove", "put", "open", "ocommand",
    "rcommand", "fightwashit",
]
OWNER_TYPES: dict[str, tuple[str, ...]] = {
    "mob": ("speech", "greet", "give", "random", "death", "fight", "hitprcnt", "act", "tell", "bribe", "all_greet", "entry", "command", "init", "reset", "hour",
            "listen", "exit"),
    "object": ("get", "drop", "wear", "give", "random", "init", "reset", "greet", "exit", "listen", "fight", "fightwashit", "wield", "throw", "remove",
               "put", "ocommand"),
    "room": ("enter", "exit", "speech", "random", "init", "reset", "hour", "listen", "open", "rcommand"),
}
"""I tipi di evento ammessi per chi possiede il trigger."""
TRIGGER_TYPES: tuple[str, ...] = tuple(dict.fromkeys(t for types in OWNER_TYPES.values() for t in types))
VARIABLES = frozenset("nitoNrR$DIOTpPlLfFcCwWzZ@#")
VAR_REF = re.compile(r"\$\{\w+\}")
"""`${nome}`: il valore di una variabile di stato di chi possiede il trigger (vuoto se non e' impostata)."""
"""Le variabili delle azioni: `$n` chi ha causato l'evento (nome breve), `$N` il suo nome (la descrizione corta se e' un mob), `$D` la
descrizione corta, `$i`/`$I` chi possiede il trigger (nome / descrizione corta), `$t` il testo dell'evento (o le monete), `$T` la descrizione
corta del personaggio secondario (l'avversario), `$o`/`$O` la descrizione corta dell'oggetto, `$p`/`$P` il nome / la descrizione corta
dell'oggetto secondario, `$r` un giocatore a caso nella stanza, `$R` un personaggio a caso (descrizione corta), `$l`/`$L` il capogruppo di
`$n`, `$f`/`$F` chi il mob segue, `$c`/`$C` chi porta l'oggetto in inventario, `$w`/`$W` chi lo porta addosso, `$z`/`$Z` l'avversario di
chi lo porta, `$@` il vnum della stanza, `$#` il numero seriale dell'oggetto, `$$` un `$`."""
ROOM_VERBS = ("mpecho", "mpechoat", "mpechoaround", "mpechozone", "mpechoworld", "mpechoworldnozone", "mpasound")
"""Azioni predefinite del motore (valgono per tutti; oggetti e stanze non hanno altro): `mpecho <testo>` a tutta la stanza,
`mpechoat [gruppo] <$x> <testo>` a `$n` (o al personaggio `$x`, o al suo gruppo), `mpechoaround` a tutti tranne lui, `mpechozone` a tutta la
zona, `mpechoworld` a tutto il mondo, `mpechoworldnozone` a tutto il mondo tranne la zona, `mpasound` alla stanza e a quelle vicine."""
MP_VERBS = ("mptransfer", "mpgoto", "mpat", "mpload", "mppurge", "mpkill", "mpforce", "mpset", "mpunset", "mpadd", "mpdamage", "mpheal",
            "mpgiveexp", "mpgivemoney", "mpcast", "mpscast", "block", "mpopen", "mpclose", "mpcommand", "mpjunk", "mpscrap", "mpprendo", "mpposo",
            "mpimpugno", "mpaggressive", "mpposition", "mpquest", "mpsetvar", "mpaddvar", "mpunsetvar", "mpcall", "mpdelay", "mplog", "mpmovecorpse",
            "mpobtadvance", "mpbreath", "mphelpclan", "mpmessage")
"""Comandi MP veri (`trigger/mpcommands.py`); oggetti e stanze possono usarli tranne `MOB_ONLY_MP` (e `mppurge self`)."""
MOB_ONLY_MP = ("mpgoto", "mpkill", "mpforce", "mpcast", "mpscast", "mpcommand", "mpjunk", "mpscrap", "mpprendo", "mpposo", "mpimpugno", "mpbreath",
               "mphelpclan", "mpmessage")
"""I comandi MP che richiedono un corpo: li usano solo i mob."""
CONDITION_KEYS = frozenset({"chance", "level", "hp", "sex", "race", "class", "carries", "is_player", "who", "time", "is_night", "is_fighting", "has_effect", "vnum", "var",
                            "sameroom", "cansee", "isimmort", "ispresent", "inroom", "position", "alignment", "gold", "mana", "move", "hit_points", "name", "text", "or",
                            "mobexists", "objexists", "mobinroom", "ovnumhere", "ovnumroom", "otypehere", "ovnuminv", "ovnumwear", "ovnumcarry",
                            "pcinzone", "pcinroom", "isweather", "isday", "ismonth", "ovnum", "objtype", "age", "numclass", "manaprcnt", "moveprcnt",
                            "goldbank", "isgroupnumber", "ischarmed", "ismounted", "isflying", "isfollow", "iskiller", "hashit", "washit", "ifsaves", "hasmonoclass",
                            "isresistant", "isimmune", "issusceptible", "isholding", "iswearing", "stat", "quest", "pvar",
                            "pcinzonenoimmo", "pcinroomnoimmo", "isgroupnumberhere", "otyperoom", "otypeinv", "otypewear", "otypecarry", "ovnumherecomplete",
                            "hasslotfilled", "ismobinvis", "zone", "opened", "lastcmd", "objval", "hasquest", "nquest"})


class Condition(BaseModel):
    """Le verifiche di un `if`: valgono tutte insieme (e). Quelle su una creatura guardano `$n` (o il mob con `who: i`)."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)
    chance: int | None = Field(default=None, ge=1, le=100)
    """`rand(n)` di MUDProg: vero n volte su 100."""
    level: int | str | None = None
    """Livello: un numero (uguale) oppure un confronto come `">= 10"` (`==`, `!=`, `<`, `<=`, `>`, `>=`)."""
    hp: int | str | None = None
    """Percentuale di punti ferita (`hitprcnt` di MUDProg), numero o confronto come `level`."""
    sex: Literal["male", "female", "other"] | None = None
    race: str | None = None
    """Id della razza."""
    class_: str | None = Field(default=None, alias="class")
    """Id della classe (anche una sola di un multiclasse)."""
    carries: Text | None = None
    """Vnum o parola chiave di un oggetto che ha addosso (in inventario o equipaggiato)."""
    is_player: bool | None = None
    """Vero se e' un giocatore, falso se e' un mob (`ispc`/`isnpc`)."""
    time: int | str | None = None
    """Ora del mondo (0-23), numero o confronto come `level` (`curtime()` di MUDProg)."""
    is_night: bool | None = None
    """Vero di notte (prima dell'alba o dopo il tramonto del mese corrente)."""
    is_fighting: bool | None = None
    """Vero se sta combattendo (`isfight`)."""
    has_effect: str | None = None
    """Ha attivo l'effetto (nome come in `AffectedByFlags`, es. `SANCTUARY`; `isaffected`)."""
    vnum: int | str | None = None
    """Vnum del mob (un giocatore non ne ha: falso), numero o confronto come `level`; con `who: i` e' il mob che ha il trigger."""
    var: dict[str, Text] | None = None
    """Variabili di stato di chi possiede il trigger (`mpset`): nome -> valore uguale, confronto numerico (`">= 3"`) o di testo (`"/ ciao"` contiene,
    `"!/ ciao"` non contiene); vuoto = non impostata. Non guarda `who`."""
    sameroom: bool | None = None
    """Vero se chi ha il trigger e `$n` sono nella stessa stanza (`sameroom`/`notsameroom`; oggetti e stanze: la stanza del trigger). Non guarda `who`."""
    cansee: bool | None = None
    """Vero se il mob che ha il trigger vede `$n` (`cansee`). Per oggetti e stanze e' sempre vero. Non guarda `who`."""
    isimmort: bool | None = None
    """Vero se e' un immortale (livello massimo oltre 50; `isimmort`)."""
    ispresent: str | None = None
    """Nome (o i nomi uniti da `-`, nell'ordine) di un giocatore o mob presente nel mondo e visibile a chi ha il trigger (`ispresent`). Non guarda `who`."""
    inroom: int | str | None = None
    """Vnum della stanza dove si trova, numero o confronto come `level` (`inroom`)."""
    position: int | str | None = None
    """Posizione come numero (0 morto, 4 dorme, 5 riposa, 6 seduto, 7 combatte, 8 in piedi, 9 in sella), numero o confronto come `level` (`position`)."""
    alignment: Literal["good", "neutral", "evil"] | None = None
    """Allineamento: `good` (350 o piu'), `evil` (-350 o meno), `neutral` (in mezzo): `isgood`, `isneutral`, `isevil`."""
    gold: int | str | None = None
    """Monete d'oro portate, numero o confronto come `level` (`goldamt`)."""
    mana: int | str | None = None
    """Punti mana attuali (`manapoints`), numero o confronto."""
    move: int | str | None = None
    """Punti movimento attuali (`movepoints`), numero o confronto."""
    hit_points: int | str | None = None
    """Punti ferita attuali (`hitpoints`), numero o confronto (`hp` e' la percentuale)."""
    name: Text | None = None
    """Il nome di chi e' guardato (`name`): testo uguale, oppure `"/ ors"` (contiene), `"!/ ors"` (non contiene), `"!= Gino"`; senza distinguere le maiuscole."""
    text: Text | None = None
    """Il testo dell'evento (`$t`: cio' che e' stato detto, il comando, le monete), con gli stessi operatori di `name`. Non guarda `who`."""
    mobexists: dict[Text, Text] | None = None
    """`mobexists(vnum) OP n`: mappa `vnum -> confronto` sul numero di mob con quel vnum nel mondo (`{1000: "> 0"}`). Non guarda `who`."""
    objexists: dict[Text, Text] | None = None
    """`objexists(vnum) OP n`: oggetti con quel vnum nel mondo (anche addosso ai giocatori; gli affittati non si contano). Non guarda `who`."""
    mobinroom: dict[Text, Text] | None = None
    """`mobinroom(vnum) OP n`: mob con quel vnum nella stanza di chi ha il trigger. Non guarda `who`."""
    ovnumhere: dict[Text, Text] | None = None
    """`ovnumhere(vnum) OP n`: oggetti con quel vnum nella stanza: a terra, portati o indossati da chi c'e' (non nei contenitori). Non guarda `who`."""
    ovnumroom: dict[Text, Text] | None = None
    """`ovnumroom(vnum) OP n`: oggetti con quel vnum a terra nella stanza. Non guarda `who`."""
    otypehere: dict[Text, Text] | None = None
    """`otypehere(tipo) OP n`: oggetti di quel tipo (nome di `ObjectType` come `ARMOR`, `arma`, `armatura`, o il numero) nella stanza, a terra o portati. Non guarda `who`."""
    ovnuminv: dict[Text, Text] | None = None
    """`ovnuminv(vnum) OP n`: oggetti con quel vnum in inventario di chi e' guardato (la visibilita' non conta)."""
    ovnumwear: dict[Text, Text] | None = None
    """`ovnumwear(vnum) OP n`: oggetti con quel vnum indossati da chi e' guardato."""
    ovnumcarry: dict[Text, Text] | None = None
    """`ovnumcarry(vnum) OP n`: oggetti con quel vnum in inventario o indossati da chi e' guardato."""
    pcinzone: int | str | None = None
    """`pcinzone() OP n`: giocatori (immortali compresi) nella zona di chi ha il trigger, numero o confronto. Non guarda `who`."""
    pcinroom: int | str | None = None
    """`pcinroom() OP n`: giocatori nella stanza di chi ha il trigger (senza argomento vnum), numero o confronto. Non guarda `who`."""
    isweather: int | str | None = None
    """`isweather() OP n`: il cielo, 0 limpido, 1 nuvoloso, 2 pioggia, 3 fulmini, numero o confronto. Non guarda `who`."""
    isday: int | str | None = None
    """`isday() OP n`: il giorno del calendario di gioco (0-34), numero o confronto. Non guarda `who`."""
    ismonth: int | str | None = None
    """`ismonth() OP n`: il mese del calendario di gioco (0-16), numero o confronto. Non guarda `who`."""
    ovnum: int | str | None = None
    """`ovnum($o) OP n`: il vnum dell'oggetto dell'evento (`$o`), numero o confronto. Non guarda `who`."""
    objtype: Text | None = None
    """`objtype($o)`: il tipo dell'oggetto dell'evento: nome di `ObjectType` (`WEAPON`, `arma`) o numero (anche con confronto). Non guarda `who`."""
    age: int | str | None = None
    """`age($*) OP n`: gli anni (solo i giocatori), numero o confronto."""
    numclass: int | str | None = None
    """`numclass($*) OP n`: quante classi ha (un mob una), numero o confronto."""
    manaprcnt: int | str | None = None
    """`manaprcnt($*) OP n`: percentuale dei punti mana, numero o confronto (`hp` per i punti ferita)."""
    moveprcnt: int | str | None = None
    """`moveprcnt($*) OP n`: percentuale dei punti movimento."""
    goldbank: int | str | None = None
    """`goldbank($*) OP n`: monete in banca (solo i giocatori)."""
    isgroupnumber: int | str | None = None
    """`isgroupnumber($*) OP n`: quanti sono nel gruppo (anche fuori stanza; 1 se non e' in gruppo)."""
    ischarmed: bool | None = None
    """`ischarmed($*)`: ha addosso l'incantesimo `charm` (effetto `CHARM`)."""
    ismounted: bool | None = None
    """`ismounted($*)`: e' in sella."""
    isflying: bool | None = None
    """`isflying($*)`: vola (effetto `FLYING`)."""
    isfollow: bool | None = None
    """`isfollow($*)`: segue qualcuno che e' nella sua stanza."""
    iskiller: bool | None = None
    """E' un giocatore segnato come assassino (`PLR_KILLER`)."""
    hashit: bool | None = None
    """`hashit($*)`: tira per colpire il suo avversario (`$T`, o chi combatte) e riesce; falso se non ha avversari. Un tiro a ogni verifica."""
    washit: bool | None = None
    """`washit($*)`: nel `fightwashit` di un oggetto, vero per chi lo porta (e' stato colpito); altrove falso."""
    ifsaves: bool | None = None
    """`ifsaves($*)`: supera un tiro salvezza contro gli incantesimi (un tiro a ogni verifica)."""
    hasmonoclass: Text | None = None
    """`hasmonoclass($*) == n`: ha quella classe: id (`thief`) o numero (0 mago, 1 chierico, 2 guerriero, 3 ladro, 4 druido, 5 monaco, 6 barbaro, 7 stregone, 8 paladino, 9 ranger, 10 psionico)."""
    isresistant: Text | None = None
    """`isresistant($*) == tipo`: e' resistente al tipo di danno (`FUOCO`, `FREDDO`, `ELETTRICITA`, `ENERGIA`, `VELENO`, `ACIDO`, `RISUCCHIO`, `ARMI_SMUSSATE`, `ARMI_DA_TAGLIO`, `ARMI_A_PUNTA`, `INCANTARE`, o un nome di `ResistanceFlags`)."""
    isimmune: Text | None = None
    """`isimmune($*) == tipo`: e' immune al tipo di danno (come `isresistant`; anche `NON_MAGICO`, `+1`..`+4` per le armi)."""
    issusceptible: Text | None = None
    """`issusceptible($*) == tipo`: e' suscettibile (vulnerabile) al tipo di danno (come `isresistant`)."""
    isholding: Text | None = None
    """`isholding($*) == vnum`: tiene in mano (luce, scudo no) un oggetto con quel vnum: impugnato, afferrato o luce."""
    iswearing: Text | None = None
    """`iswearing($*) == vnum`: ha addosso (in qualunque posizione) un oggetto con quel vnum."""
    stat: dict[Literal["str", "int", "wis", "con", "dex", "cha"], Text] | None = None
    """`str($*) OP n`... : mappa `caratteristica -> confronto` (`{str: "> 15", dex: "< 17"}`)."""
    quest: dict[str, Text] | None = None
    """Stato di quest di zona di chi e' guardato: mappa `id della quest -> stato`, uno fra `none` (mai iniziata), `active` (in corso),
    `ready` (in corso con tutti gli obiettivi fatti), `done` (completata e non in corso). Vedi `docs/quest.md`."""
    pvar: dict[str, Text] | None = None
    """Variabili persistenti di un giocatore (`mpsetvar`, `mpaddvar`): come `var` (uguale, confronto numerico, `/` contiene) ma su chi e' guardato;
    un mob non le ha e la condizione e' falsa."""
    pcinzonenoimmo: int | str | None = None
    """Come `pcinzone` senza gli immortali. Non guarda `who`."""
    pcinroomnoimmo: int | str | None = None
    """Come `pcinroom` senza gli immortali. Non guarda `who`."""
    isgroupnumberhere: int | str | None = None
    """`isgroupnumberhere($*) OP n`: quanti del gruppo di chi e' guardato sono nella sua stanza (1 se non e' in gruppo)."""
    otyperoom: dict[Text, Text] | None = None
    """`otyperoom(tipo) OP n`: oggetti di quel tipo a terra nella stanza (non nei contenitori). Non guarda `who`."""
    otypeinv: dict[Text, Text] | None = None
    """`otypeinv(tipo) OP n`: oggetti di quel tipo in inventario di chi e' guardato."""
    otypewear: dict[Text, Text] | None = None
    """`otypewear(tipo) OP n`: oggetti di quel tipo indossati da chi e' guardato."""
    otypecarry: dict[Text, Text] | None = None
    """`otypecarry(tipo) OP n`: oggetti di quel tipo in inventario o indossati da chi e' guardato."""
    ovnumherecomplete: dict[Text, Text] | None = None
    """`ovnumherecomplete(vnum) OP n`: come `ovnumhere` ma conta anche gli oggetti dentro i contenitori. Non guarda `who`."""
    hasslotfilled: Text | None = None
    """`hasslotfilled($*) == posizione`: ha un oggetto nella posizione (nome di `ObjectWearPosition`: `HEAD`, `WIELD`, `FINGER_L`...)."""
    ismobinvis: bool | None = None
    """`ismobinvis($*)`: e' invisibile (effetto `INVISIBLE`)."""
    zone: Text | None = None
    """`zone`: l'id della zona di chi ha il trigger (testo uguale, o `/` contiene, `!=`...). Non guarda `who`."""
    opened: dict[str, bool] | None = None
    """`opened(dir)`: mappa `direzione -> vero/falso`; vera se l'uscita in quella direzione (`north`, `nord`, `n`...) della stanza di chi ha il trigger
    esiste e non e' chiusa. Non guarda `who`."""
    lastcmd: Text | None = None
    """Il comando scritto da chi e' guardato subito prima di quello in corso (nome del comando; testo uguale, `/`, `!=`)."""
    objval: dict[str, Text] | None = None
    """`objval#($o) OP n`: mappa `campo del prototipo -> confronto` sull'oggetto dell'evento (`$o`): `{dice_count: ">= 2", armor_class: "> 10"}`.
    Il campo e' quello del tipo dell'oggetto (`object/schema/loader_object.py`); un campo che l'oggetto non ha rende falsa la condizione. Non guarda `who`."""
    hasquest: Text | None = None
    """`hasquest($*) == id`: ha in corso la quest di zona `id` (`active` o `ready`)."""
    nquest: int | str | None = None
    """`nquest($*) OP n`: quante quest di zona ha in corso."""
    or_: list["Condition"] | None = Field(default=None, alias="or", min_length=1)
    """`OR`: vera se lo e' almeno una delle condizioni elencate (ognuna con le sue chiavi e il suo `who`); si combina in "e" con le altre chiavi."""
    who: Literal["n", "i", "any"] = "n"
    """Chi guardano le verifiche: `n` chi ha causato l'evento (default), `i` il mob stesso, `any` i giocatori nella stanza (visibili al
    mob, senza `nohassle`): vera se le regge uno di loro, che nel `then` diventa `$n` (serve ai `random`, dove `$n` non c'e')."""


Condition.model_rebuild()


class IfBlock(BaseModel):
    """`if`/`else`: se la condizione e' vera le azioni di `then`, altrimenti quelle di `else`."""

    model_config = ConfigDict(populate_by_name=True)
    if_: Condition = Field(alias="if")
    then: list["Action"] = Field(min_length=1)
    else_: list["Action"] = Field(default_factory=list, alias="else")


Action = Union[str, IfBlock]
IfBlock.model_rebuild()


def if_depth(actions: list[Action]) -> int:
    """Quanti `if` stanno uno dentro l'altro, al massimo."""
    return max((1 + if_depth([*a.then, *a.else_]) for a in actions if isinstance(a, IfBlock)), default=0)


class Trigger(BaseModel):
    """Un trigger: quando succede `type` (e `argument` e `chance` lo permettono) chi lo possiede esegue le `actions`."""

    id: str | None = Field(default=None, pattern=r"^\w+$")
    """Un nome per richiamare le azioni con `mpcall <id>` da un altro trigger dello stesso possessore (o da un programma di zona)."""
    type: TriggerType
    """Mob: `speech` (qualcuno dice una parola nella stanza), `greet` (un giocatore entra), `give` (riceve un oggetto), `random`
    (a ogni giro dei mob), `death` (muore), `fight` (a ogni round di combattimento), `hitprcnt` (i PF scendono sotto la percentuale
    `argument`, una volta per combattimento), `act` (vede un'azione in stanza il cui testo contiene `argument`), `tell` (un giocatore gli
    dice qualcosa con `tell`), `bribe` (riceve almeno `argument` monete), `all_greet` (qualcuno, anche un mob o chi non vede, entra; sostituisce `greet`), `entry`
    (il mob stesso entra in una stanza), `command` (un giocatore scrive in stanza il comando `argument`). Oggetto: `get`, `drop`, `wear`, `give` (qualcuno lo
    prende, lascia, indossa, da'), `random`. Stanza: `enter`, `exit` (qualcuno entra, esce), `speech`, `random`. `random` di oggetti
    e stanze scatta a ogni giro dei mob con la probabilita' `chance`; gli oggetti a terra, addosso a chi li porta o dentro un
    contenitore usano la stanza di chi li ha. `init` (la zona si apre la prima volta) e `reset` (a ogni reset della zona, compreso il
    primo): mob, oggetti e stanze della zona; per ognuno scatta solo il primo trigger di quel tipo. `hour` (mob e stanze): a ogni
    ora di gioco, oppure solo a quella indicata in `argument` (1-24, 24 = mezzanotte; vuoto o -1 = ogni ora).
    `listen` (mob, stanze e oggetti: qualcuno dice qualcosa in stanza con `say`, `argument` come `speech`), `exit` (anche mob e oggetti:
    qualcuno esce dalla stanza), `greet` e `fight` anche per gli oggetti (a terra o addosso a chi c'e'; `fight`: chi li porta sta per
    colpire), `fightwashit` (oggetto: chi lo porta addosso viene colpito), `wield`, `throw`, `remove`, `put` (oggetto: chi lo porta lo
    impugna, lancia, toglie, mette in un contenitore: `$P`), `open` (stanza: qualcuno apre una porta, `argument` le parole chiave
    dell'uscita), `ocommand` (oggetto a terra o addosso a chi scrive) e `rcommand` (stanza): `argument` e' `p <azione bersaglio>`
    (la coppia puo' stare ovunque nel comando) oppure `i <azione bersaglio>` (all'inizio). `command` scatta anche per i comandi dei
    mob. In `get`, `drop`, `wear`, `wield`, `throw`, `remove`, `put`, `open`, `command`, `ocommand` e `rcommand` il comando `block` (o
    `block: true`) annulla l'azione."""
    argument: Text = ""
    """`speech`/`tell`/`act`: parole chiave separate da spazi (basta una), oppure `p <frase>` per una frase intera; `give`: vnum o
    parola chiave dell'oggetto; `hitprcnt`: percentuale 1-100; `bribe`: monete minime; vuoto = qualunque. Ignorato dagli altri."""
    block: bool = False
    """Se il trigger scatta l'azione in corso (il comando del giocatore) non viene eseguita: vale per `command` e per gli eventi di
    oggetti e stanze che precedono un'azione (vedi `type`); come il comando `block` nelle azioni."""
    chance: int = Field(default=100, ge=1, le=100)
    """Probabilita' in percentuale che l'evento faccia scattare le azioni (come il numero di `greet_prog` di MUDProg)."""
    actions: list[Action] = Field(min_length=1)
    """Comandi in ordine (`say Ciao $n`), come se li avesse scritti il mob, oppure blocchi `if`/`then`/`else`; variabili in `VARIABLES`."""
    _from_spec: bool = PrivateAttr(default=False)

    @property
    def from_spec(self) -> bool:
        """Viene dalla `spec:` del mob (`tables/specs.yaml`) e non dai suoi `triggers:`."""
        return self._from_spec

    def as_spec(self) -> "Trigger":
        """Una copia segnata come trigger di una spec."""
        copy = self.model_copy()
        copy._from_spec = True
        return copy

    @model_validator(mode="after")
    def _check(self) -> "Trigger":
        if self.type in ("hitprcnt", "bribe") and not (self.argument.strip().isdigit() and int(self.argument) >= 1):
            raise ValueError(f"il trigger {self.type} vuole in argument un numero positivo")
        if self.type == "command" and not self.argument.strip():
            raise ValueError("il trigger command vuole in argument il nome del comando")
        if self.type == "hitprcnt" and int(self.argument) > 100:
            raise ValueError("hitprcnt: la percentuale e' al massimo 100")
        if self.type == "hour" and self.argument.strip() not in ("", "-1") and not (self.argument.strip().isdigit() and 1 <= int(self.argument) <= 24):
            raise ValueError("hour: argument vuoto o -1 (ogni ora) oppure un'ora da 1 a 24")
        if self.type in ("ocommand", "rcommand") and not re.fullmatch(r"[pi] \S+( \S+)*", self.argument.strip()):
            raise ValueError(f"{self.type}: argument vuole 'p' o 'i' e poi l'azione e il bersaglio (es. 'i premo borchia')")
        if if_depth(self.actions) > balance.limits.trigger_if_depth_max:
            raise ValueError(f"al massimo {balance.limits.trigger_if_depth_max} if uno dentro l'altro")
        return self


class Program(BaseModel):
    """Un programma di zona: azioni con un nome, che qualunque trigger richiama con `mpcall <id>`."""

    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^\w+$")
    actions: list[Action] = Field(min_length=1)
    """Come le `actions` di un trigger; chi richiama il programma ne e' il possessore (`$i`, `mpset`...)."""

    @model_validator(mode="after")
    def _check(self) -> "Program":
        if if_depth(self.actions) > balance.limits.trigger_if_depth_max:
            raise ValueError(f"al massimo {balance.limits.trigger_if_depth_max} if uno dentro l'altro")
        return self


class ProgramsFile(BaseModel):
    """Un file `program*.yaml` di zona."""

    model_config = ConfigDict(extra="forbid")
    programs: list[Program] = Field(default_factory=list)
