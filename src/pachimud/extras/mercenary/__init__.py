"""Estensione opzionale: i mercenari (manuale del giocatore 9.3, `docs/mercenari.md`).

Si attiva con `extensions: [pachimud.extras.mercenary]` in `pachimud.yaml`; spenta, il gioco non ha ne' i comandi `hire`/`dismiss`, ne' la spec
`agente_mercenari`, ne' il campo `mercenary:` dei mob (`validate` lo segnala). Non ha tabelle nel database: lo stato di un assoldo vive in
`Mob.ext` (un mercenario non sopravvive al riavvio, come prima). Schema per gli altri sistemi: `docs/estensioni-opzionali.md`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en e contenuti YAML (l'agenzia di RavnFjord) dell'estensione."""


def register() -> None:
    """Registra campo dei mob, spec, comandi e paga a ogni ora-mud (importare i moduli basta)."""
    from pachimud.extras.mercenary import commands, specs  # noqa: F401
    from pachimud.extras.mercenary.setup import setup

    setup()
