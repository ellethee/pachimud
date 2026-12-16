from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pachimud.config import PachimudConfig
    from pachimud.server.pachimud_server import PachimudServer


@dataclass(slots=True)
class BaseManager:
    """Base class for all managers in the game, providing common functionality and structure."""

    srv: PachimudServer

    @property
    def cfg(self) -> PachimudConfig:
        """La configurazione del server, letta dal server che contiene il manager."""
        return self.srv.cfg
