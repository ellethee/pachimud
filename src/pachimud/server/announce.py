"""Avvisi del gioco a tutti i giocatori in gioco o ai soli immortali (le righe `Sysmess:` di `mudlog`)."""

from __future__ import annotations

from logging import getLogger
from typing import Any

from pachimud.character.saving import is_immortal

log = getLogger(__name__)


def announce(srv: Any, key: str, *, immortals: bool = False, **params: Any) -> None:
    """Manda `key` (tradotta nella lingua di ognuno, con `params`) a chi e' in gioco; con `immortals` solo agli immortali. Una
    connessione rotta non ferma gli altri."""
    for player in list(srv.pcs.values()):
        ch = getattr(player, "character", None)
        if ch is None or getattr(ch, "room", None) is None or ch.room.is_void or (immortals and not is_immortal(ch)):
            continue  # chi e' ancora al login non riceve
        try:
            ch.message(ch.t(key, **params))
        except Exception:
            log.debug("Avviso %s non consegnato a %s", key, getattr(ch, "name", "?"), exc_info=True)
