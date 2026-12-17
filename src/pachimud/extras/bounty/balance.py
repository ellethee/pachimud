"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/bounty.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.extras.bounty import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/bounty.yaml`."""

    model_config = ConfigDict(extra="forbid")

    bounty_per_level: int = Field(ge=0)
    hunters_fee: int = Field(ge=0)
    revenge_level: int = Field(ge=1)


balance = game_settings("bounty", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
