"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): tabella, regole su PKILL e morte, caricamento all'avvio, giro al secondo."""

from pachimud.api import death_save, gmcp_package, model_module, on_event, pvp_allowed
from pachimud.extras.clanwar import service


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    model_module("pachimud.extras.clanwar.models")
    pvp_allowed(service.allows_pvp)
    death_save(service.saver)
    on_event("startup", service.load_wars)
    on_event("death", service.on_death)
    on_event("second", service.update)
    on_event("login", service.remind)
    gmcp_package("Clan.War")(service.gmcp_info)
