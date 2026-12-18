"""I numeri di gioco dell'estensione: i valori stanno in `definitions/tables/psionic.yaml`, qui ci sono solo nomi, tipi e limiti."""

from pydantic import BaseModel, ConfigDict, Field

from pachimud.api import game_settings
from pachimud.extras.psionic import definitions_path


class Balance(BaseModel):
    """Il contenuto di `tables/psionic.yaml`."""

    model_config = ConfigDict(extra="forbid")

    strength_die: dict[str, int] = Field(default_factory=dict)
    """Le facce del dado di Forza di `psi strength` per classe di chi lancia: vale il piu' grande fra le sue classi."""
    default_strength_die: int = Field(ge=1)
    """Le facce per le classi che `strength_die` non nomina."""

    def die_for(self, class_ids: list[str]) -> int:
        """Le facce del dado di chi lancia con le classi `class_ids`."""
        return max((self.strength_die.get(cid, self.default_strength_die) for cid in class_ids), default=self.default_strength_die)


balance = game_settings("psionic", Balance, definitions_path)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
