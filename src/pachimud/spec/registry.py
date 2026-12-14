"""Registro delle `spec_proc` (procedure speciali di mob, oggetti e stanze) e loro smistamento.

Una spec si scrive come funzione `func(owner, event, **ctx) -> bool` registrata col decoratore del suo tipo:

    @mob_special("guardia_cittadina")
    def guardia_cittadina(mob, event, **ctx): ...

`owner` e' il mob, l'oggetto o la stanza; `event` e' uno di:
- `pulse`: ogni giro dei mob (mob libero, oggetto ovunque sia, stanza); `fight`: giro di un mob che combatte;
- `enter`: qualcuno e' entrato nella stanza (`who`), nella stanza o in quella del mob;
- `command`: un giocatore (`who`) ha scritto un comando (`name`, `args`) nella stanza; con `True` il comando e' annullato.
La funzione ignora gli eventi che non le interessano (ritorna `False`). Il nome e' snake_case; si usa nel campo `spec:` del prototipo.
Un'estensione (`pachimud.extensions`) puo' registrare le sue spec nello stesso modo."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from pachimud.common.registry import Registry

log = logging.getLogger(__name__)

SpecFunc = Callable[..., bool]
_REGISTRY: dict[str, Registry[str, SpecFunc]] = {kind: Registry(f"{kind}_special") for kind in ("mob", "object", "room")}


def _decorator(kind: str) -> Callable[[str], Callable[[SpecFunc], SpecFunc]]:
    def special(name: str) -> Callable[[SpecFunc], SpecFunc]:
        """Registra la funzione come spec `name` di questo tipo."""

        def register(func: SpecFunc) -> SpecFunc:
            return _REGISTRY[kind].register(name, func)

        return register

    return special


mob_special = _decorator("mob")
object_special = _decorator("object")
room_special = _decorator("room")


def unregister(kind: str, name: str) -> bool:
    """Toglie la spec `name` di `kind` (`mob`, `object`, `room`); `True` se c'era."""
    return _REGISTRY[kind].unregister(name)


def handler(kind: str, name: str | None) -> SpecFunc | None:
    """La funzione registrata per la spec `name` di `kind`, se c'e'."""
    return _REGISTRY[kind].get(name) if name else None


def names(kind: str) -> set[str]:
    """I nomi registrati per `kind`."""
    return set(_REGISTRY[kind])


def spec_of(kind: str, owner: Any) -> str | None:
    """Il nome della spec di un mob, di una stanza o (dal prototipo) di un oggetto."""
    return getattr(getattr(owner, "proto", owner) if kind == "object" else owner, "spec", None)


def run(kind: str, owner: Any, event: str, **ctx: Any) -> bool:
    """Chiama la spec di `owner` per `event`; un errore della spec viene loggato e vale `False` (non ferma il giro)."""
    func = handler(kind, spec_of(kind, owner))
    if func is None:
        return False
    try:
        return bool(func(owner, event, **ctx))
    except Exception:
        log.exception("spec_proc %s: errore per %r", spec_of(kind, owner), owner)
        return False


def _present(room: Any, who: Any = None) -> list[tuple[str, Any]]:
    """Chi nella stanza (e addosso a `who`) puo' avere una spec: la stanza, i mob svegli, gli oggetti a terra e quelli di `who`."""
    out: list[tuple[str, Any]] = [("room", room)]
    from pachimud.mob.behavior import is_free  # in funzione: rompe un ciclo di import

    out += [("mob", m) for m in list(room.characters_present) if getattr(m, "is_mob", False) and is_free(m)]
    out += [("object", o) for o in list(room.objects_present)]
    if who is not None:
        out += [("object", o) for o in [*who.inventory, *who.equipped.values()]]
    return out


def room_event(room: Any, event: str, who: Any = None, **ctx: Any) -> bool:
    """Smista `event` alle spec della stanza, dei mob e degli oggetti presenti (e di quelli di `who`); `True` se una l'ha gestito."""
    if room is None or not any(_REGISTRY.values()):
        return False
    handled = False
    for kind, owner in _present(room, who if event == "command" else None):
        if owner is not who and run(kind, owner, event, who=who, **ctx):
            handled = True
    return handled


def pulse(srv: Any) -> None:
    """Il giro delle spec di stanze e oggetti (quelle dei mob sono nel giro dei mob, `mob.behavior`)."""
    manager = getattr(srv, "zone_manager", None)
    if manager is None or not (_REGISTRY["room"] or _REGISTRY["object"]):
        return
    for room in list(manager.rooms.values()):
        run("room", room, "pulse")
        for obj in list(room.objects_present):
            _pulse_object(obj)


def _pulse_object(obj: Any) -> None:
    """La spec dell'oggetto e di quanto contiene."""
    run("object", obj, "pulse")
    for inner in list(getattr(obj, "contents", ())):
        _pulse_object(inner)
