"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): calendario al secondo, scalpi su uccisione, invasori che risparmiano i novizi, file di zona, GMCP."""

from datetime import datetime
from typing import Any

from pachimud.api import aggression_spare, gmcp_package, on_event, zone_file
from pachimud.extras.invasion.check import check_invasions
from pachimud.extras.invasion.schema import LoaderInvasionsFile
from pachimud.extras.invasion.service import gmcp_info, invalidate, on_kill, spares, tick


def _gmcp(player: Any) -> dict[str, Any]:
    """`Invasion.Info` del giocatore (le invasioni sono del mondo, uguali per tutti)."""
    return gmcp_info(player.server, datetime.now())


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    on_event("second", tick)
    on_event("kill", on_kill)
    on_event("zone_reload", invalidate)
    aggression_spare(spares)
    zone_file("invasion", LoaderInvasionsFile, check_invasions, schema_name="invasions")
    gmcp_package("Invasion.Info")(_gmcp)
