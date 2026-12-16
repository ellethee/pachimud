"""Il mondo che contiene una creatura: `PachimudServer`, importato solo per i tipi (niente ciclo a runtime)."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pachimud.server.pachimud_server import PachimudServer as World  # noqa: F401 - l'alias lo importa `creature`
