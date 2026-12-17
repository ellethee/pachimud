"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): il campo `market:` degli oggetti e la materia prima che non si prende con `take`."""

from typing import Any

from pachimud.extras.market.balance import balance
from pachimud.api import object_field, take_refusal
from pachimud.extras.market import rules
from pachimud.extras.market.schema import MarketProto


@take_refusal
def raw_material(character: Any, item: Any, container: Any) -> str | None:
    """Dal livello 6 una materia prima a terra non si prende con `take` (8.5.4: serve `market collect`)."""
    if container is None and character.level >= balance.min_level and rules.category(item) == rules.RAW:
        return "market_raw"
    return None


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    object_field("market", MarketProto)
