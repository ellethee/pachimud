"""Eventi per mob ed estensioni (`hour` a ogni ora-mud, poi il calendario). I mob di PachiMud non hanno ancora
procedure speciali: chi ne scrive una (o un'estensione) si iscrive con `subscribe`."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
import inspect
import logging

from pachimud.common.registry import Registry, in_module, key_of, module_of

EVENTS = ("startup", "second", "hour", "week", "month", "spring", "summer", "fall", "winter", "kill", "death", "login", "enter", "zone_reload")
"""Eventi di tempo (`startup` all'avvio, `second` a ogni secondo, `hour`, calendario): `callback(server)`. Eventi di gioco: `kill(killer, victim)`
dopo l'uccisione di un mob, `death(victim, killer)` prima della morte di una creatura, `login(character)` all'ingresso in gioco, `enter(character)` subito dopo
(con `emit_async`: l'ascoltatore puo' essere una coroutine, es. per leggere il DB). `startup(server)` e' emesso con `emit_async`;
`zone_reload(server)` dopo la ricarica di una zona (chi tiene in memoria i suoi file li rilegge)."""


class _Listeners(Registry[str, list[Callable[..., Any]]]):
    """Il registro degli ascoltatori: per ogni evento una lista (piu' funzioni per chiave, ciascuna una volta per `modulo.nome`), per questo
    fotografia, ripristino e pulizia lavorano dentro le liste, che restano le stesse."""

    def snapshot(self) -> Any:
        """Una copia delle liste."""
        return {e: list(ls) for e, ls in self.items()}

    def restore(self, saved: Any) -> None:
        """Rimette in ogni lista gli ascoltatori della fotografia."""
        for event, listeners in saved.items():
            self[event][:] = listeners

    def unregister_module(self, prefix: str) -> int:
        """Toglie gli ascoltatori definiti in `prefix` o nei suoi sottomoduli; ritorna quanti."""
        count = 0
        for listeners in self.values():
            mine = [f for f in listeners if in_module(module_of(f), prefix)]
            listeners[:] = [f for f in listeners if f not in mine]
            count += len(mine)
        return count

    def revert(self, saved: Any) -> None:
        """La fine di `isolated`: restano gli ascoltatori della fotografia e quelli di `pachimud`."""
        for event, listeners in saved.items():
            self[event][:] = [f for f in self[event] if f in listeners or in_module(module_of(f), "pachimud")]


_listeners: Registry[str, list[Callable[..., Any]]] = _Listeners("event")
_listeners.update({name: [] for name in EVENTS})


def subscribe(event: str, callback: Callable[..., Any]) -> None:
    """Chiama `callback` a ogni `event` (uno di `EVENTS`; gli argomenti sono quelli descritti sopra)."""
    key = key_of(callback)
    _listeners[event][:] = [c for c in _listeners[event] if key_of(c) != key]  # ricaricare un'estensione non duplica
    _listeners[event].append(callback)


def emit(event: str, *args: Any) -> None:
    """Avvisa chi e' iscritto a `event`; un errore di un ascoltatore non ferma gli altri ne' il tempo."""

    for callback in list(_listeners[event]):
        try:
            callback(*args)
        except Exception:  # noqa: BLE001
            logging.getLogger(__name__).exception("ascoltatore di %s fallito", event)


async def emit_async(event: str, *args: Any) -> None:
    """Come `emit`, ma attende gli ascoltatori che sono coroutine (lavori sul DB all'avvio o all'ingresso in gioco); un errore non ferma gli altri."""
    for callback in list(_listeners[event]):
        try:
            if inspect.isawaitable(result := callback(*args)):
                await result
        except Exception:  # noqa: BLE001
            logging.getLogger(__name__).exception("ascoltatore di %s fallito", event)
