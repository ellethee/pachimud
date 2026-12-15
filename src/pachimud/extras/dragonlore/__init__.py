"""Estensione opzionale: la consapevolezza del drago (`docs/dragonlore.md`).

Si attiva con `extensions: [pachimud.extras.dragonlore]` in `pachimud.yaml`; spenta, non esistono il comando `dragonlore`, la spec `saggio_dei_draghi`,
il conteggio dei draghi uccisi ne' la resistenza ai soffi. Lo stato sta nella tabella `ext_dragonlore` (`ch.ext["dragonlore"]`)."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione (i saggi del mondo non ci sono: `docs/dragonlore.md` dice come scriverli, con un esempio in `examples/eventi/`)."""


def register() -> None:
    """Registra stato per personaggio, comando, spec e agganci (importare i moduli basta)."""
    from pachimud.api import character_state, model_module
    from pachimud.extras.dragonlore import commands, service, specs  # noqa: F401
    from pachimud.extras.dragonlore.models import DragonLoreState

    character_state("dragonlore", DragonLoreState)
    model_module("pachimud.extras.dragonlore.models")
    service.setup()
