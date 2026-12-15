"""Estensione opzionale: la raccolta di materie prime (`docs/raccolta.md`): il comando `gather` (`raccogli`) fa trovare erbe, minerali e legname
nelle stanze coperte da un giacimento (`gather*.yaml` di zona), per stanza o per tipo di terreno.

Si attiva con `extensions: [pachimud.extras.gather]` in `pachimud.yaml`; spenta, non esiste il comando e il nucleo resta com'e'. Nessuna tabella: le
scorte dei giacimenti sono in memoria (un riavvio le riempie). Le materie prime sono oggetti normali (di solito `RAW_MATERIAL`) delle zone."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en e zona di esempio dell'estensione."""


def register() -> None:
    """Registra il comando (importare il modulo basta), la lettura dei `gather*.yaml` e il controllo di `validate`."""
    from pachimud.extras.gather import commands  # noqa: F401
    from pachimud.extras.gather.setup import setup

    setup()
