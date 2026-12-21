from . import core_routes  # noqa: F401  (registra le route dei pacchetti che il client ci manda: Core.*)
from . import generic_routes  # noqa: F401  (`Char.Vitals.Get`, `Char.Status.Get`, `Room.Info.Get`)
from .dispatcher import gmcp_router

__all__ = ["gmcp_router"]
