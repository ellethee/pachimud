"""Il giro periodico del GMCP: ai client che hanno chiesto i pacchetti manda quelli cambiati (`Ticker.gmcp`, ogni secondo a scaglioni)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.hooks import GMCP_PACKAGES

if TYPE_CHECKING:
    from pachimud.server.player import Player


def sync(player: Player) -> None:
    """Rimanda i pacchetti di `player` che sono cambiati dall'ultimo invio: vitali, stato, stanza e quelli delle estensioni
    (`gmcp_package`). Il pacchetto che il client non ha chiesto non si calcola nemmeno."""
    if getattr(player, "character", None) is None:
        return
    player.send_char_vitals()
    player.send_char_status()
    player.send_room_info()
    for name, payload in list(GMCP_PACKAGES.items()):
        if player.wants(name):
            player.send_changed(name, payload(player))
