"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): lettura dei `gather*.yaml` e controllo di `validate`."""

from typing import Any

from pachimud.api import zone_file, zone_loader
from pachimud.config.loader import load_yaml
from pachimud.extras.gather import service
from pachimud.extras.gather.check import check_deposits
from pachimud.extras.gather.schema import GatherFile


@zone_loader
def load_zone_deposits(zone: Any, manager: Any) -> None:
    """Registra i giacimenti (`gather*.yaml`) della zona."""
    catalog = service.catalog(manager)
    for gather_file in (f for path in zone.paths for f in sorted(path.rglob("gather*.yaml"))):
        for deposit in load_yaml(gather_file, GatherFile).deposits:
            catalog[deposit.id] = deposit


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    zone_file("gather", GatherFile, check_deposits)
