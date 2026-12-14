"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): le lettere `%z`/`%Z` del prompt e i campi `an`/`an_max` di `Char.Vitals`."""

from pachimud.api import prompt_token, vitals_field
from pachimud.extras.necromancer import souls


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    prompt_token("z")(souls.souls_of)
    prompt_token("Z")(souls.souls_max)
    vitals_field(souls.vitals)
