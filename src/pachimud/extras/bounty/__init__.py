"""Estensione opzionale: le taglie e i cacciatori di taglie (manuale del giocatore 9.6, p. 158).

Si attiva con `extensions: [pachimud.extras.bounty]` in `pachimud.yaml`; spenta, uccidere un protetto non assegna cacciatori, non esistono i comandi
`ransom`/`hunters` ne' la spec `cacciatore_di_taglie` e `guarnigione`. Lo stato sta nella tabella `ext_bounty` (`ch.ext["bounty"]`). Schema per gli altri sistemi: `docs/estensioni-opzionali.md`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione (i cacciatori del mondo non ci sono: `docs/bounty.md` dice come scriverli)."""


def register() -> None:
    """Registra comandi, spec, agganci (importare i moduli basta) e lo stato per personaggio (`ext_bounty`)."""
    from pachimud.api import character_state, model_module
    from pachimud.extras.bounty import commands, specs  # noqa: F401
    from pachimud.extras.bounty.models import BountyState
    from pachimud.extras.bounty.setup import setup

    character_state("bounty", BountyState)
    model_module("pachimud.extras.bounty.models")
    setup()
