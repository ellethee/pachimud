"""I registri dei punti di estensione (handler di magia, spec_proc, comandi, intercettatori, regole di `hooks.py`...) e come tenerli in ordine.

Ogni decoratore (`@spell_handler`, `@mob_special`, `@command`...) scrive in un `Registry` (`common/registry.py`) che si iscrive da se' in
`REGISTRIES`. Qui c'e' il modo di fotografarli e ripristinarli tutti (`snapshot`/`restore`), di toglierne tutto cio' che arriva da un modulo
(`unregister_module`, usato dalla ricarica delle estensioni) e un contesto per i test (`isolated`): a fine blocco spariscono le registrazioni
fatte dal codice che non e' di PachiMud e tornano com'erano quelle sostituite; gli handler di serie restano. Cio' che un registro ha di
particolare (alias e gruppi dei comandi, tabelle degli stati per personaggio, liste di ascoltatori) sta nella sua sottoclasse."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

# moduli del nucleo con un registro: importati qui, nell'ordine di sempre, perche' l'ordine di import del pacchetto non cambi
import pachimud.hooks  # noqa: F401
from pachimud.common.registry import REGISTRIES
import pachimud.mob.schema.extra_fields  # noqa: F401
import pachimud.object.schema.extra_fields  # noqa: F401
from pachimud.skill.handlers import load_builtin_handlers
import pachimud.spec.registry  # noqa: F401
import pachimud.weather.events  # noqa: F401

Snapshot = dict[str, Any]
"""Nome del registro -> la sua fotografia (`Registry.snapshot`)."""


def _load_builtin() -> None:
    """Fa registrare i comandi e gli handler di serie (a caricamento pigro), cosi' una fotografia li comprende."""
    from pachimud.command import discover_commands  # in funzione: rompe un ciclo di import

    discover_commands()
    load_builtin_handlers()


def snapshot() -> Snapshot:
    """Una copia di tutti i registri (ascoltatori di eventi e gruppi di comandi compresi), da dare a `restore`."""
    _load_builtin()
    return {name: registry.snapshot() for name, registry in REGISTRIES.items()}


def restore(snap: Snapshot) -> None:
    """Rimette i registri com'erano nella fotografia `snap`."""
    for name, saved in snap.items():
        REGISTRIES[name].restore(saved)


def unregister_module(prefix: str) -> int:
    """Toglie da ogni registro cio' che e' definito nel modulo `prefix` o nei suoi sottomoduli; ritorna quante voci."""
    return sum(registry.unregister_module(prefix) for registry in list(REGISTRIES.values()))


@contextmanager
def isolated() -> Iterator[None]:
    """Per i test: a fine blocco spariscono le registrazioni nuove fatte da codice che non e' di `pachimud` (estensioni, test) e
    tornano le voci che il blocco ha sostituito. Le voci di serie (moduli `pachimud.*`) restano, anche se importate nel blocco."""
    before = snapshot()
    try:
        yield
    finally:
        for name, saved in before.items():
            REGISTRIES[name].revert(saved)
