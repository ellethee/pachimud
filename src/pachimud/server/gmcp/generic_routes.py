"""Le richieste `<Pacchetto>.Get` dei pacchetti di ogni client: rimandano lo stato corrente, senza far riconoscere il client italiano."""

from typing import Any, Callable

from . import schemas
from .dispatcher import gmcp_router


def _reply(package: str, payload: Callable[[Any], dict[str, Any]]) -> None:
    """Registra `<package>.Get`: risponde con `payload(player)` anche se il client non ha chiesto il pacchetto (e' una richiesta)."""

    def handler(player: Any, data: schemas.GMCPBaseModel) -> None:
        """Rimanda `package` al client (niente prima del login)."""
        if getattr(player, "character", None) is not None:
            player.send_gmcp(package, payload(player), force=True)

    gmcp_router.route(f"{package}.Get", schemas.GMCPBaseModel)(handler)


_reply("Char.Vitals", lambda p: p.vitals_payload())
_reply("Char.Status", lambda p: p.status_payload())
_reply("Room.Info", lambda p: p.room_payload())
