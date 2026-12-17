"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/clan.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.extras.clan import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/clan.yaml`."""

    model_config = ConfigDict(extra="forbid")

    max_members: int = Field(ge=1)
    max_aspirants: int = Field(ge=0)
    max_circle: int = Field(ge=1)
    max_commanders: int = Field(ge=1)
    glory_for_channel: int = Field(ge=0)


balance = game_settings("clan", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
