"""Le richieste `*.Get` del client grafico italiano: rimandano i pacchetti richiesti (e fanno riconoscere il client)."""

from typing import Any

from . import schemas
from .dispatcher import gmcp_router
from . import italian


class EqSlot(schemas.GMCPBaseModel):
    """`Char.Eq.Get {posizione: N}`: l'indice dello slot (0-22)."""

    posizione: int = 0


def _resend(player: Any) -> None:
    """Il client chiede lo stato: lo si rimanda tutto (cancellata la memoria di quanto gia' inviato)."""

    player.gmcp_italian = True
    player.gmcp_sent.clear()
    player.gmcp_eq = {}
    player.gmcp_affects = {}
    player.gmcp_warned.clear()
    italian.sync(player)


def _get(player: Any, data: schemas.GMCPBaseModel) -> None:
    _resend(player)


for _name in ("Char.Status.Get", "Char.Affects.Get", "Char.Eq.GetAll", "World.Time.Get", "World.Weather.Get", "Char.Sri.Get"):
    gmcp_router.route(_name, schemas.GMCPBaseModel)(_get)


@gmcp_router.route("Char.Eq.Get", EqSlot)
def handle_eq_get(player: Any, data: EqSlot) -> None:
    """Un solo slot: l'oggetto indossato (niente se vuoto)."""

    if getattr(player, "character", None) is None:  # GMCP prima del login
        return
    player.gmcp_italian = True
    for event in italian.eq_at(player.character, data.posizione):
        player.send_gmcp("Char.Eq", event, force=True)
