"""Le richieste `<Pacchetto>.Get`: rimandano lo stato corrente del pacchetto, anche se il client non lo ha chiesto con `Core.Supports.*`."""

from typing import Any, Callable

from . import schemas
from .dispatcher import gmcp_router
from .state import STATE_PACKAGES


def reply_to_get(package: str, payload: Callable[[Any], Any]) -> None:
    """Registra `<package>.Get`: risponde con `payload(player)` anche se il client non ha chiesto il pacchetto (e' una richiesta)."""

    def handler(player: Any, data: schemas.GMCPBaseModel) -> None:
        """Rimanda `package` al client (niente prima del login)."""
        if getattr(player, "character", None) is not None:
            if (reply := payload(player)) is not None:
                player.gmcp_sent[package] = reply  # il giro periodico non lo rimanda subito dopo
                player.send_gmcp(package, reply, force=True)

    gmcp_router.route(f"{package}.Get", schemas.GMCPBaseModel)(handler)


for _name, _payload in STATE_PACKAGES.items():
    reply_to_get(_name, _payload)
