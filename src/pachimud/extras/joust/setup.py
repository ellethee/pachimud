"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): lettura dei `joust*.yaml`, regole su PKILL, morte e uscita, giro al secondo."""

from typing import Any

from pachimud.api import command_interceptor, death_save, gmcp_package, on_event, pvp_allowed, quit_blocker, spell_blocker, zone_file, zone_loader
from pachimud.config.loader import load_yaml
from pachimud.extras.joust import service
from pachimud.extras.joust.check import check_arenas
from pachimud.extras.joust.schema import JoustFile


@zone_loader
def load_zone_arenas(zone: Any, manager: Any) -> None:
    """Registra le arene (`joust*.yaml`) della zona."""
    catalog = manager.rooms.ext.setdefault("joust", {})
    for joust_file in zone.files("joust*.yaml"):
        for arena in load_yaml(joust_file, JoustFile).arenas:
            catalog[arena.id] = arena


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    zone_file("joust", JoustFile, check_arenas)
    pvp_allowed(service.allows_pvp)
    death_save(service.saver)
    quit_blocker(service.no_quit)
    command_interceptor(service.intercept)
    spell_blocker(service.no_escape)
    on_event("second", service.update)
    on_event("login", service.rescue)
    gmcp_package("Clan.Joust")(service.gmcp_info)
