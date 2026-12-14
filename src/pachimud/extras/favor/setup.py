"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): lettura dei `deities*.yaml`, favore per uccisioni e decadimento orario."""

from typing import Any

from pachimud.api import on_event, zone_file, zone_loader
from pachimud.config.loader import load_yaml
from pachimud.extras.favor import service
from pachimud.extras.favor.check import check_deities
from pachimud.extras.favor.schema import DeityFile


@zone_loader
def load_zone_deities(zone: Any, manager: Any) -> None:
    """Registra le divinita' (`deities*.yaml`) della zona."""
    catalog = manager.rooms.ext.setdefault("favor", {})
    for deity_file in (f for path in zone.paths for f in sorted(path.rglob("deities*.yaml"))):
        for deity in load_yaml(deity_file, DeityFile).deities:
            catalog[deity.id] = deity


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    zone_file("deities", DeityFile, check_deities)
    on_event("kill", service.on_kill)
    on_event("hour", service.hour)
