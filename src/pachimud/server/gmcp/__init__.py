from . import core_routes  # noqa: F401  (registra le route dei pacchetti che il client ci manda: Core.*)
from . import italian_routes  # noqa: F401  (le richieste `*.Get` del client italiano)
from .dispatcher import gmcp_router

__all__ = ["gmcp_router"]
