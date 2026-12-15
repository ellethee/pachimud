"""Hook Python per negozi speciali (`shop.handler` nel YAML del mob).

Un handler e' una funzione `(keeper, character, action, words) -> bool` con `action` in `buy`, `sell`, `list`, `value`: se
ritorna vero ha gestito lui il comando e il negozio di serie non fa nulla. Si registra con `@shop_handler("nome")` o si indica
come `pacchetto.modulo:funzione`."""

from __future__ import annotations

from collections.abc import Callable
from logging import getLogger
from typing import TYPE_CHECKING

from pachimud.common.registry import Registry, resolve_ref

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

log = getLogger(__name__)

ShopHandler = Callable[["Creature", "Creature", str, list[str]], bool]
_HANDLERS: Registry[str, ShopHandler] = Registry("shop_handler")


def shop_handler(name: str) -> Callable[[ShopHandler], ShopHandler]:
    """Decoratore: registra la funzione come handler `name` (un nome gia' usato viene sostituito)."""

    def register(func: ShopHandler) -> ShopHandler:
        return _HANDLERS.register(name, func)

    return register


def unregister_shop_handler(name: str) -> bool:
    """Toglie l'handler `name` (`True` se c'era)."""
    return _HANDLERS.unregister(name)


def resolve_handler(ref: str) -> ShopHandler | None:
    """L'handler registrato come `ref`, o quello indicato da `pacchetto.modulo:funzione`; `None` (e un avviso) se non c'e'."""
    if (func := resolve_ref(_HANDLERS, ref)) is None:
        log.warning("Handler di negozio sconosciuto: %s", ref)
    return func
