"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/invasion.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.extras.invasion import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/invasion.yaml`."""

    model_config = ConfigDict(extra="forbid")

    max_scalps: int = Field(ge=1)
    killer_bonus: float = Field(ge=0, le=1)
    reforge_min_level: int = Field(ge=0)
    march_every: int = Field(ge=1)


balance = game_settings("invasion", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
