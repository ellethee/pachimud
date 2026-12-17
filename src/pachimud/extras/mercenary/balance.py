"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/mercenary.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.extras.mercenary import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/mercenary.yaml`."""

    model_config = ConfigDict(extra="forbid")

    max_hours: int = Field(ge=1)
    tax_hours: int = Field(ge=0)
    max_online: int = Field(ge=0)
    max_level: int = Field(ge=1)
    objective_hours: int = Field(ge=1)


balance = game_settings("mercenary", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
