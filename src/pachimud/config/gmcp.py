"""Il profilo del client grafico italiano (`server/gmcp/italian.py`): le parole dei pacchetti GMCP e le soglie con cui si scelgono.

I valori stanno in `definitions/tables/gmcp.yaml`; un mondo li cambia con un suo `tables/gmcp.yaml` che contiene solo le sezioni da
cambiare (regola di fusione di `config/tables.py`: una lista si sostituisce intera, una mappa si fonde voce per voce). `profile` e'
l'istanza in vigore. I nomi dei campi e i numeri del protocollo (`pf`, `Room.Chars.id`...) restano nel codice: sono il contratto col client.
Nei testi `{o}` diventa `o` (`a` per una donna). Le parole sono quelle del client italiano, non passano dai cataloghi di traduzione."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.config.presentation import AffectLetter, Ladder
from pachimud.config.tables import settings


class WearWords(BaseModel):
    """Le due parole di `Char.Eq` per una fascia di usura."""

    model_config = ConfigDict(extra="forbid")

    usage: str
    """`usura`."""
    damage: str
    """`danneggiamento`."""


class WearStep(WearWords):
    """Una fascia di usura: vale per una perdita (da 0 a 1) minore di `limit`."""

    limit: float


class WearLoss(BaseModel):
    """L'usura di un oggetto indossato: nessuna perdita, le fasce crescenti (`<`), oltre l'ultima."""

    model_config = ConfigDict(extra="forbid")

    intact: WearWords
    steps: list[WearStep] = Field(min_length=1)
    beyond: WearWords

    def pick(self, loss: float) -> WearWords:
        """Le parole della fascia di una perdita da 0 a 1."""
        if loss <= 0:
            return self.intact
        return next((s for s in self.steps if loss < s.limit), self.beyond)


class Words(BaseModel):
    """Le parole singole dei pacchetti."""

    model_config = ConfigDict(extra="forbid")

    yes: str
    no: str
    none: str
    """`Char.Status.r_danno`: la riduzione del danno non esiste in PachiMud."""
    resistance: str
    immunity: str
    block: str
    """La voce di `Char.Sri` per chi ha un oggetto o un effetto che blocca."""
    other_type: str
    """`tipo` di un oggetto che `object_types` non nomina."""


class GmcpProfile(BaseModel):
    """Il contenuto di `tables/gmcp.yaml`."""

    model_config = ConfigDict(extra="forbid")

    alignment: Ladder
    """`allineamento`: l'allineamento fino a cui vale la parola (`<=`), crescente; nove parole, con `{o}`."""
    armor: Ladder
    """`armatura`: la CA minima di ogni fascia (`>=`), decrescente (la CA scende con le armature, 100 = nudo)."""
    bonus: Ladder
    """`b_colpire` e `b_danno`: il bonus minimo di ogni fascia (`>=`), decrescente."""
    condition: Ladder
    """`stato` di un nemico: la percentuale di vita minima (`>=`), decrescente."""
    hour: Ladder
    """`World.Time.ora`: l'ora di gioco minima (`>=`), decrescente."""
    wear_loss: WearLoss
    language_names: dict[str, str]
    """Id della lingua -> nome che il client mostra (`lingua_attiva`)."""
    buffs: list[AffectLetter]
    """Effetti -> lettera di `Char.Groups.flags` (maiuscola attivo, minuscola in scadenza), nell'ordine di priorita' del client."""
    slots: dict[str, str]
    """Posizione di equipaggiamento (`ObjectWearPosition`) -> nome che il client mostra; l'ordine dei primi 23 e' quello degli indici di `Char.Eq.Get`."""
    object_types: dict[str, str]
    """Tipo di oggetto -> nome in maiuscolo; gli altri sono `words.other_type`."""
    resistances: dict[str, str]
    """`ResistanceFlags` -> nome di `Char.Sri`."""
    wear_numbers: dict[str, int]
    """Flag di indossabilita' -> numero di `posizione` di `Char.Inv`, `Room.Objs` e `Shop.Objs` (il client sceglie l'icona; -1 = non si indossa)."""
    look_types: dict[str, str]
    """Chi si guarda (`room`, `mob`, `object`, `player`) -> `tipo` di `Char.Look` e di `MP.Event.elemento`."""
    words: Words


profile = settings("gmcp", GmcpProfile, PACKAGED_DEFINITIONS)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
