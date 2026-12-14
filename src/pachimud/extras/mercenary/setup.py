"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): il campo `mercenary:` dei mob e la paga a ogni ora-mud."""

from pachimud.api import mob_field, on_event
from pachimud.extras.mercenary.schema import MercenaryProto
from pachimud.extras.mercenary.service import hour


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    mob_field("mercenary", MercenaryProto)
    on_event("hour", hour)
