"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/necromancer.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.character.race.kinds import Kind
from pachimud.extras.necromancer import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/necromancer.yaml`."""

    model_config = ConfigDict(extra="forbid")

    base_souls: int = Field(ge=0)
    objective_level: int = Field(ge=0)
    soulless: list[Kind]


balance = game_settings("necromancer", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
