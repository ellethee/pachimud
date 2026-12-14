"""Estensione opzionale: le giostre di clan (`docs/giostre.md`): due clan si sfidano N contro N in un'arena, a morte senza perdite, per punti.

Si attiva con `extensions: [pachimud.extras.joust]` in `pachimud.yaml` insieme a `pachimud.extras.clan` (usa la gloria e il diario dei clan); spenta, non esiste
il comando `joust` (`clgiostra`) e il nucleo resta com'e'. Le arene sono in `joust*.yaml` di zona. Nessuna tabella propria: le giostre in corso sono in memoria
(un riavvio le annulla) e lo storico sono le note del diario dei due clan."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione."""


def register() -> None:
    """Registra il comando, le regole su PKILL, morte e uscita, l'intercettatore dei comandi di fuga e il giro al secondo."""
    from pachimud.extras.joust import commands  # noqa: F401
    from pachimud.extras.joust.setup import setup

    setup()
