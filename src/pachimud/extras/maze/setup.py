"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): lettura dei `mazes*.yaml` e pulizia delle istanze abbandonate."""

from typing import Any

from pachimud.api import on_event, zone_file, zone_loader
from pachimud.config.loader import load_yaml
from pachimud.extras.maze import service
from pachimud.extras.maze.check import check_maze
from pachimud.extras.maze.schema import LoaderMazeFile


@zone_loader
def load_zone_mazes(zone: Any, manager: Any) -> None:
    """Registra i modelli (`mazes*.yaml`) della zona; le istanze vive restano dove sono."""
    models = service.state(manager).models
    for maze_file in (f for path in zone.paths for f in sorted(path.rglob("mazes*.yaml"))):
        for model in load_yaml(maze_file, LoaderMazeFile).mazes:
            models[model.id] = (model, zone)


def _clean(srv: Any) -> None:
    """Ogni secondo: le istanze vuote da troppo si distruggono."""
    service.update(srv)


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    zone_file("mazes", LoaderMazeFile, check_maze)
    on_event("second", _clean)
