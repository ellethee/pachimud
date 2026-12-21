from logging import getLogger
from typing import Any

from . import schemas
from .dispatcher import gmcp_router

log = getLogger(__name__)


@gmcp_router.route("Core.Hello", schemas.CoreHello)
async def handle_core_hello(player: Any, data: schemas.CoreHello):
    """Il client si presenta: ne tengo nome e versione."""
    player.gmcp_client = f"{data.client} {data.version}"
    log.info("Client GMCP: %s", player.gmcp_client)


@gmcp_router.route("Core.Ping", schemas.GMCPBaseModel)
def handle_core_ping(player: Any, data: schemas.GMCPBaseModel) -> None:
    """Il client misura il ritardo: si risponde con `Core.Ping` senza corpo."""
    player.send_gmcp("Core.Ping")


@gmcp_router.route("Core.KeepAlive", schemas.GMCPBaseModel)
def handle_core_keepalive(player: Any, data: schemas.GMCPBaseModel) -> None:
    """Il client dice di essere vivo: niente da fare, i byte ricevuti azzerano da soli il timeout di inattivita' di telnetlib3."""


def _package_names(data: schemas.CoreSupports) -> set[str]:
    """Nomi dei pacchetti senza versione e in minuscolo: `["Char 1", "Room.Info 1"]` -> `{"char", "room.info"}`."""
    return {entry.split()[0].lower() for entry in data.root if entry.strip()}


@gmcp_router.route("Core.Supports.Set", schemas.CoreSupports)
def handle_core_supports_set(player: Any, data: schemas.CoreSupports):
    """Il client sostituisce l'elenco dei pacchetti che vuole ricevere."""
    player.gmcp_supports = _package_names(data)


@gmcp_router.route("Core.Supports.Add", schemas.CoreSupports)
def handle_core_supports_add(player: Any, data: schemas.CoreSupports):
    """Aggiunge i pacchetti GMCP dichiarati dal client ai supportati."""
    player.gmcp_supports |= _package_names(data)


@gmcp_router.route("Core.Supports.Remove", schemas.CoreSupports)
def handle_core_supports_remove(player: Any, data: schemas.CoreSupports):
    """Toglie dai pacchetti GMCP supportati quelli che il client dichiara di non supportare piu'."""
    player.gmcp_supports -= _package_names(data)
