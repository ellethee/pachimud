"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/expedition.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.extras.expedition import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/expedition.yaml`."""

    model_config = ConfigDict(extra="forbid")

    circle: int = Field(ge=1)
    min_scalps: int = Field(ge=0)


balance = game_settings("expedition", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
