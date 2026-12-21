"""Le richieste `<Pacchetto>.Get`: rimandano lo stato corrente del pacchetto, anche se il client non lo ha chiesto con `Core.Supports.*`."""

from typing import Any, Callable

from . import schemas
from .dispatcher import gmcp_router


def reply_to_get(package: str, payload: Callable[[Any], dict[str, Any]]) -> None:
    """Registra `<package>.Get`: risponde con `payload(player)` anche se il client non ha chiesto il pacchetto (e' una richiesta)."""

    def handler(player: Any, data: schemas.GMCPBaseModel) -> None:
        """Rimanda `package` al client (niente prima del login)."""
        if getattr(player, "character", None) is not None:
            reply = player.gmcp_sent[package] = payload(player)  # il giro periodico non lo rimanda subito dopo
            player.send_gmcp(package, reply, force=True)

    gmcp_router.route(f"{package}.Get", schemas.GMCPBaseModel)(handler)


reply_to_get("Char.Vitals", lambda p: p.vitals_payload())
reply_to_get("Char.Status", lambda p: p.status_payload())
reply_to_get("Room.Info", lambda p: p.room_payload())
