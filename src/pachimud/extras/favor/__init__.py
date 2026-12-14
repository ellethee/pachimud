"""Estensione opzionale: le divinita' e il favore divino (`docs/favori.md`).

Si attiva con `extensions: [pachimud.extras.favor]` in `pachimud.yaml`; spenta, il gioco non ha ne' i comandi `devote`/`tribute`/`invoke`, ne' la spec
`altare`, ne' i file `deities*.yaml`, ne' le condizioni `isfavorpc`/`isfavorprofile` e l'azione `mpfavor` dei trigger. Lo stato sta nella tabella
`ext_favor` (`ch.ext["favor"]`). Schema per gli altri sistemi: `docs/estensioni-opzionali.md`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione (le divinita' del mondo non ci sono: `docs/favori.md` dice come scriverle)."""


def register() -> None:
    """Registra stato per personaggio, comandi, spec, condizioni e azione dei trigger, agganci (importare i moduli basta)."""
    from pachimud.api import character_state, model_module
    from pachimud.extras.favor import commands, specs, triggers  # noqa: F401
    from pachimud.extras.favor.models import FavorState
    from pachimud.extras.favor.setup import setup

    character_state("favor", FavorState)
    model_module("pachimud.extras.favor.models")
    setup()
