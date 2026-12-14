"""Estensione opzionale: le sfide uno contro uno (manuale del giocatore 8.3, pp. 111-113).

Si attiva con `extensions: [pachimud.extras.challenge]` in `pachimud.yaml`; spenta, non esiste il comando `challenge` (`sfida`), il PKILL resta
vietato fuori dall'arena (regola del nucleo) e niente impedisce di uscire dal gioco. Lo stato (vittorie, sconfitte, punti) e' nella colonna `duel` della
tabella dei personaggi (nessuna tabella propria); le sfide in corso sono in memoria. Schema per gli altri sistemi: `docs/estensioni-opzionali.md`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione."""


def register() -> None:
    """Registra il comando, le regole su PKILL, morte e uscita, il giro al secondo e lo stato per personaggio (`ext_challenge`)."""
    from pachimud.api import character_state, model_module
    from pachimud.extras.challenge import commands  # noqa: F401
    from pachimud.extras.challenge.models import ChallengeState
    from pachimud.extras.challenge.setup import setup

    character_state("challenge", ChallengeState)
    model_module("pachimud.extras.challenge.models")
    setup()
