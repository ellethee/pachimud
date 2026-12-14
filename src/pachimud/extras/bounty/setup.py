"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): taglie su uccisione, ricercato ucciso, cacciatori che tornano al login."""

from pachimud.api import on_event
from pachimud.extras.bounty.service import on_death, on_kill, respawn_hunters


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    on_event("kill", on_kill)
    on_event("death", on_death)
    on_event("login", respawn_hunters)
