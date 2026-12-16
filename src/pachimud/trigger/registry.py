"""Condizioni (`if:`) e azioni dei trigger scritte in Python da un'estensione.

    from pachimud.api import trigger_action, trigger_condition

    @trigger_condition("ha_oro_extra")           # nel YAML: `- if: {ha_oro_extra: 100}`
    def ha_oro_extra(value, ctx, who) -> bool:
        return who is not None and who.gold >= int(value)

    @trigger_action("saluta_forte")              # nel YAML: `- saluta_forte $n`
    def saluta_forte(args, ctx) -> bool:
        ...

`value` e' il valore YAML della chiave (numero, testo, lista, mappa); `who` e' chi guarda la condizione (`$n`, o il mob con `who: i`);
`args` sono le parole dell'azione dopo il nome (variabili `$x` gia' espanse); `ctx` e' il `Ctx` del motore (`owner`, `actor`, `room`,
`text`, `item`, `srv`). Un'azione ritorna `False` solo per fermare il trigger (come `mppurge self`). Un'eccezione e' loggata: la
condizione vale falso, l'azione non fa nulla. I nomi non possono coincidere con quelli di serie."""

from __future__ import annotations

import re
from collections.abc import Callable
from logging import getLogger
from typing import TYPE_CHECKING, Any

from pachimud.common.registry import Registry
from pachimud.trigger.schema import CONDITION_KEYS, MP_VERBS, ROOM_VERBS

if TYPE_CHECKING:
    from pachimud.trigger.engine import Ctx

log = getLogger(__name__)

ConditionFunc = Callable[[Any, "Ctx", Any], bool]
ActionFunc = Callable[[list[str], "Ctx"], bool | None]
CONDITIONS: Registry[str, ConditionFunc] = Registry("trigger_condition")
ACTIONS: Registry[str, ActionFunc] = Registry("trigger_action")
_NAME = re.compile(r"[a-z][a-z0-9_]*")


def _check_name(kind: str, name: str, taken: frozenset[str] | set[str]) -> None:
    """Il nome e' un identificatore minuscolo e non coincide con uno di serie."""
    if not _NAME.fullmatch(name):
        raise ValueError(f"{kind} '{name}': il nome deve essere minuscolo (lettere, cifre, _) e iniziare con una lettera")
    if name in taken:
        raise ValueError(f"{kind} '{name}': il nome e' gia' di serie, sceglierne un altro")


def trigger_condition(name: str) -> Callable[[ConditionFunc], ConditionFunc]:
    """Decoratore: registra `func(value, ctx, who) -> bool` come condizione `name` degli `if:`. Un nome gia' registrato da un'altra
    estensione viene sostituito; uno di serie e' un errore (`ValueError`)."""
    _check_name("condizione", name, CONDITION_KEYS)

    def register(func: ConditionFunc) -> ConditionFunc:
        return CONDITIONS.register(name, func)

    return register


def trigger_action(name: str) -> Callable[[ActionFunc], ActionFunc]:
    """Decoratore: registra `func(args, ctx) -> bool | None` come azione `name` dei trigger (di mob, oggetti e stanze). Un nome di
    serie (`mpecho*`, comandi MP, comandi gia' registrati) e' un errore (`ValueError`)."""
    from pachimud.command.registry import COMMANDS  # in funzione: rompe l'unico ciclo fra moduli (command.registry -> saving -> creature -> trigger.engine -> trigger.registry)

    _check_name("azione", name, {*ROOM_VERBS, *MP_VERBS, *COMMANDS})

    def register(func: ActionFunc) -> ActionFunc:
        return ACTIONS.register(name, func)

    return register


def unregister_trigger_condition(name: str) -> bool:
    """Toglie la condizione `name` (`True` se c'era)."""
    return CONDITIONS.unregister(name)


def unregister_trigger_action(name: str) -> bool:
    """Toglie l'azione `name` (`True` se c'era)."""
    return ACTIONS.unregister(name)


def check_extra(extra: dict[str, Any], ctx: Ctx, who: Any) -> bool:
    """Vere tutte le condizioni Python di `extra` (le chiavi non di serie di un `if:`); una chiave non registrata e' falsa."""
    for name, value in extra.items():
        func = CONDITIONS.get(name)
        if func is None:
            return False
        try:
            if not func(value, ctx, who):
                return False
        except Exception:
            log.exception("trigger: condizione '%s' fallita", name)
            return False
    return True
