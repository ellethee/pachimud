"""Estensione opzionale: la casa da gioco con la slot machine (`docs/casa-da-gioco.md`).

Si attiva con `extensions: [pachimud.extras.casino]` in `pachimud.yaml`; spenta, non esiste il comando `play`/`gioca` ne' la spec di stanza
`casa_da_gioco` e l'obiettivo GAMBLER non avanza. Nessuna tabella: il jackpot progressivo sta in memoria."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione."""


def register() -> None:
    """Registra comando e spec (importare i moduli basta)."""
    from pachimud.extras.casino import commands, specs  # noqa: F401
