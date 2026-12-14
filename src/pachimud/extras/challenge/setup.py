"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): regole su PKILL, morte e uscita, e l'inizio/fine delle sfide a ogni secondo."""

from pachimud.api import death_rule, on_event, pvp_allowed, quit_blocker
from pachimud.extras.challenge import service


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    pvp_allowed(service.allows_pvp)
    death_rule(service.settle)
    quit_blocker(service.no_quit)
    on_event("second", service.update)
