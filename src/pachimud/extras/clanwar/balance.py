"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/clanwar.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.extras.clanwar import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/clanwar.yaml`."""

    model_config = ConfigDict(extra="forbid")

    circle: int = Field(ge=1)
    warlord_total: int = Field(ge=1)
    """Punteggio minimo del suo clan per l'obiettivo SIGNORE DELLA GUERRA."""
    warlord_single: int = Field(ge=1)
    """Uccisioni personali minime per lo stesso obiettivo."""
    gmcp_states: dict[str, str]
    """Le parole di `Clan.War.stato`: `none` fuori da una guerra, poi una per stato della guerra (`offer`, `scheduled`, `active`)."""


balance = game_settings("clanwar", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
