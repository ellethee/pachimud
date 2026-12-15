"""Estensione opzionale: le spedizioni di clan (`docs/spedizioni-di-clan.md`): il Cerchio di Comando lancia una spedizione in una zona 'dimensionale', i membri
entrano entro un tempo limite, ogni mob ucciso dai partecipanti vale uno scalpo; a obiettivo raggiunto, a fine tempo o a comando la spedizione termina con premi al clan.

Si attiva con `extensions: [pachimud.extras.clan, pachimud.extras.expedition]` in `pachimud.yaml` (usa la gloria e il diario dei clan); spenta, non esiste il comando
`expedition` (`spedizione`). Le spedizioni sono in `expedition*.yaml` di zona. Nessuna tabella propria: quelle in corso sono in memoria (un riavvio le annulla)."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione."""


def register() -> None:
    """Registra il comando e gli agganci (evento `kill`, giro al secondo, rientro al login)."""
    from pachimud.extras.expedition import commands  # noqa: F401
    from pachimud.extras.expedition.setup import setup

    setup()
