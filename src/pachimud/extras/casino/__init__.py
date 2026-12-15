"""Estensione opzionale: la casa da gioco con la slot machine (`docs/casa-da-gioco.md`).

Si attiva con `extensions: [pachimud.extras.casino]` in `pachimud.yaml`; spenta, non esiste il comando `play`/`gioca` ne' la spec di stanza
`casa_da_gioco` e l'obiettivo GAMBLER non avanza. Il montepremi del jackpot sta nella tabella `ext_casino` (`models.py`), caricata all'avvio."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione."""


def register() -> None:
    """Registra comando, spec, tabella e caricamento del montepremi all'avvio."""
    from pachimud.api import model_module, on_event
    from pachimud.extras.casino import commands, service, specs  # noqa: F401

    model_module("pachimud.extras.casino.models")
    on_event("startup", service.load_pool)
