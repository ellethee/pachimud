"""Estensione opzionale: i labirinti, stanze generate a runtime da un modello (`mazes*.yaml`, `docs/labirinti.md`).

Si attiva con `extensions: [pachimud.extras.maze]` in `pachimud.yaml`; spenta, il gioco non ha i file `mazes*.yaml` (`validate` li segnala)
ne' le azioni dei trigger `mpgenerate`, `mpdestroy`, `mpclean`. Nessuna tabella nel database: le istanze vivono in memoria e un riavvio le
cancella. Schema per gli altri sistemi: `docs/estensioni-opzionali.md`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione."""


def register() -> None:
    """Registra file di zona, azioni dei trigger e pulizia periodica (importare i moduli basta)."""
    from pachimud.extras.maze import actions  # noqa: F401
    from pachimud.extras.maze.setup import setup

    setup()
