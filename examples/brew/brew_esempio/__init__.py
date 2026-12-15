"""Estensione di esempio: il comando `brew` (distillare pozioni da ricette YAML). Spiega in un posto solo come si scrive un'estensione con un file di zona
proprio (`brew*.yaml`), il suo controllo in `validate`, un comando e i testi it/en. Vedi `docs/esempio-brew.md`.

Si attiva con una riga in `pachimud.yaml` (il percorso e' la cartella che contiene il pacchetto `brew_esempio`):

    extensions: ["/percorso/examples/brew:brew_esempio"]
"""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent.parent / "definitions"
"""Contenuti del pacchetto (testi e zone di esempio): il caricatore delle estensioni li aggiunge da solo agli strati."""


def register() -> None:
    """Registra il file di zona `brew*.yaml` e il comando (importare i moduli basta)."""
    from brew_esempio import commands  # noqa: F401
    from brew_esempio.setup import setup

    setup()
