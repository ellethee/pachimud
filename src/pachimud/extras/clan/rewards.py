"""Gloria e diario di clan per le estensioni che chiudono con un esito (giostre, guerre, spedizioni)."""

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

log = logging.getLogger(__name__)

_TASKS: set[asyncio.Task[None]] = set()
"""I lavori sul DB in corso: senza un riferimento il ciclo di eventi potrebbe scartarli a meta'."""


async def award(srv: Any, tag: str, delta: int, note: str) -> None:
    """Gloria (`delta`, se non zero) e nota di diario al clan `tag` (sul DB); un clan sciolto non riceve nulla."""
    from pachimud.extras.clan import service as clans  # in funzione: l'estensione dei clan puo' non essere accesa

    clan = await clans.clan_by_tag(srv, tag)
    if clan is not None:
        if delta:
            await clans.add_glory(srv, clan, delta)
        await clans.diary_add(srv, clan.id, note)


def spawn(coro: Coroutine[Any, Any, None], label: str) -> None:
    """Avvia il lavoro sul DB senza attenderlo; l'errore si registra con `label` (l'evento di gioco non si ferma per questo)."""
    task = asyncio.get_running_loop().create_task(coro)
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)
    task.add_done_callback(lambda t: t.cancelled() or t.exception() is None or log.error(label, exc_info=t.exception()))
