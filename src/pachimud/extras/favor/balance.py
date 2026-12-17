"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/favor.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.extras.favor import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/favor.yaml`."""

    model_config = ConfigDict(extra="forbid")

    limit: int = Field(ge=1)
    offer_wait: int = Field(ge=0)
    offer_max: int = Field(ge=1)
    kill_enemy: int
    kill_ally: int
    align_band: int = Field(ge=0)


balance = game_settings("favor", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
