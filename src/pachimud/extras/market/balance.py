"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/market.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.extras.market import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/market.yaml`."""

    model_config = ConfigDict(extra="forbid")

    min_level: int = Field(ge=1)
    roles: list[tuple[int, int]] = Field(min_length=8, max_length=8)
    stall_limit: int = Field(ge=1)
    licence_days: int = Field(ge=1)
    licence_transactions: int = Field(ge=0)
    keep_limit: int = Field(ge=0)
    board_hours: int = Field(ge=1)
    prestige: dict[str, int]


balance = game_settings("market", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
