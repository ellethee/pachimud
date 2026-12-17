"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/challenge.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.extras.challenge import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/challenge.yaml`."""

    model_config = ConfigDict(extra="forbid")

    step_seconds: int = Field(ge=1)
    preparation_seconds: int = Field(ge=0)
    duration_seconds: int = Field(ge=1)
    exp_loss_percent: int = Field(ge=0, le=100)
    points_per_win: int = Field(ge=0)
    ranking_from: int = Field(ge=0)


balance = game_settings("challenge", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
