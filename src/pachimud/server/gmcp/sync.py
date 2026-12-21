"""Il giro periodico del GMCP: ai client che hanno chiesto i pacchetti manda quelli cambiati (`Ticker.gmcp`, ogni secondo a scaglioni)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.hooks import GMCP_PACKAGES

from . import combat, effects, items, people  # noqa: F401  (`effects`, `items`, `people` si iscrivono a `keyed.LISTS`)
from .keyed import sync_lists
from .state import STATE_PACKAGES

if TYPE_CHECKING:
    from pachimud.server.player import Player


def sync(player: Player) -> None:
    """Rimanda i pacchetti di `player` che sono cambiati dall'ultimo invio: quelli di `STATE_PACKAGES`, quelli delle estensioni
    (`gmcp_package`) e le liste (`keyed.sync_lists`). Il pacchetto che il client non ha chiesto non si calcola nemmeno."""
    if getattr(player, "character", None) is None:
        return
    combat.end_round(player)  # prima dei pacchetti: `Combat.Share` riparte da zero quando finisce il combattimento
    for name, payload in [*STATE_PACKAGES.items(), *GMCP_PACKAGES.items()]:
        if player.wants(name) and (data := payload(player)) is not None:
            player.send_changed(name, data)
    sync_lists(player)
