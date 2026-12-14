from dataclasses import dataclass

from pachimud.server.base_manager import BaseManager


@dataclass
class RoomManager(BaseManager):
    """Use ZoneManager to access and manage rooms within zones."""
