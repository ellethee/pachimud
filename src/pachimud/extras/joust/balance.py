"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/joust.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.extras.joust import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/joust.yaml`."""

    model_config = ConfigDict(extra="forbid")

    circle: int = Field(ge=1)
    gmcp_stages: dict[str, str]
    """Le parole di `Clan.Joust.fase`: `none` fuori da una giostra, poi una per fase (`offer`, `prepare`, `fight`)."""


balance = game_settings("joust", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
