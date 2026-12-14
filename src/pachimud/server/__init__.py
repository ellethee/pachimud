"""Il server: `PachimudServer` e `Player` si importano alla prima richiesta, cosi' `server.instance` si puo' usare da modelli e comandi."""

from typing import TYPE_CHECKING, Any

from .instance import get_server

if TYPE_CHECKING:
    from .pachimud_server import PachimudServer
    from .player import Player

__all__ = ["get_server", "PachimudServer", "Player"]


def __getattr__(name: str) -> Any:
    """Importa `PachimudServer` e `Player` quando servono (PEP 562)."""
    if name == "PachimudServer":
        from .pachimud_server import PachimudServer  # in funzione: rompe un ciclo di import

        return PachimudServer
    if name == "Player":
        from .player import Player  # in funzione: rompe un ciclo di import

        return Player
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
