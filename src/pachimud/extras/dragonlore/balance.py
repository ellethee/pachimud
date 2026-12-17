"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/dragonlore.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.extras.dragonlore import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/dragonlore.yaml`."""

    model_config = ConfigDict(extra="forbid")

    fee: int = Field(ge=0)
    reduction: int = Field(ge=0, le=100)
    slain_needed: int = Field(ge=0)


balance = game_settings("dragonlore", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
