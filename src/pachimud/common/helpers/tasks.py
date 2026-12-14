"""Task asincroni "lancia e dimentica" che non vengono raccolti dal garbage collector e non perdono le eccezioni."""

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

log = logging.getLogger(__name__)

_tasks: set[asyncio.Task[Any]] = set()
"""Riferimenti forti: Python tiene solo un riferimento debole ai task in esecuzione."""


def _done(task: asyncio.Task[Any]) -> None:
    """Toglie il task dall'insieme e logga l'eccezione con cui e' finito (se non e' stato annullato)."""
    _tasks.discard(task)
    if not task.cancelled() and (exc := task.exception()) is not None:
        log.error("Task %s terminato con un errore", task.get_name(), exc_info=exc)


def spawn(coro: Coroutine[Any, Any, Any]) -> asyncio.Task[Any]:
    """Lancia `coro` nel loop in esecuzione e ne tiene il riferimento fino alla fine."""
    task = asyncio.get_running_loop().create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_done)
    return task
