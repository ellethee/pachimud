"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): lettura degli `expedition*.yaml`, uccisioni, giro al secondo, rientro al login."""

from typing import Any

from pachimud.api import on_event, zone_file, zone_loader
from pachimud.config.loader import load_yaml
from pachimud.extras.expedition import service
from pachimud.extras.expedition.check import check_expeditions
from pachimud.extras.expedition.schema import ExpeditionFile


@zone_loader
def load_zone_expeditions(zone: Any, manager: Any) -> None:
    """Registra le spedizioni (`expedition*.yaml`) della zona."""
    catalog = manager.rooms.ext.setdefault("expedition", {})
    for file in (f for path in zone.paths for f in sorted(path.rglob("expedition*.yaml"))):
        for exp in load_yaml(file, ExpeditionFile).expeditions:
            catalog[exp.id] = exp


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    zone_file("expedition", ExpeditionFile, check_expeditions)
    on_event("kill", service.on_kill)
    on_event("second", service.update)
    on_event("login", service.rescue)
