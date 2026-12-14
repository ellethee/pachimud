"""Hook Python delle magie (`handler:` di `skills/*.yaml`): per cio' che i dati non bastano a descrivere.

Un handler e' una funzione `(skill, caster, target, level) -> None`, registrata con `@spell_handler("nome")` (anche da
un'estensione) o indicata nel YAML come `pacchetto.modulo:funzione`. Gira dopo gli effetti dichiarativi della magia."""

from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar
from importlib import import_module
from logging import getLogger
from typing import TYPE_CHECKING, Any

from pachimud.common.registry import Registry

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill

log = getLogger(__name__)

SpellHandler = Callable[["LoaderSkill", "Creature", "Creature", int], None]
ObjectHandler = Callable[["LoaderSkill", "Creature", Any, int], None]
CAST_WORD: ContextVar[str] = ContextVar("CAST_WORD", default="")
"""La parola che segue la magia in `cast` (`cast 'conjure elemental' fire`): serve alle magie senza bersaglio (`IGNORE`)."""
CAST_REST: ContextVar[tuple[str, ...]] = ContextVar("CAST_REST", default=())
"""Le parole dopo la magia in `cast` (bersaglio compreso): `mind 'telekinesis' orco north` -> `("orco", "north")`."""
_HANDLERS: Registry[str, SpellHandler] = Registry("spell_handler")
_OBJECT_HANDLERS: Registry[str, ObjectHandler] = Registry("object_handler")


def spell_handler(name: str) -> Callable[[SpellHandler], SpellHandler]:
    """Decoratore: registra la funzione come handler `name` (un nome gia' usato viene sostituito, come ogni strato di contenuti)."""

    def register(func: SpellHandler) -> SpellHandler:
        return _HANDLERS.register(name, func)

    return register


def unregister_spell_handler(name: str) -> bool:
    """Toglie l'handler `name` (`True` se c'era). Utile ai test e alla ricarica delle estensioni."""
    return _HANDLERS.unregister(name)


def unregister_object_handler(name: str) -> bool:
    """Toglie l'`object_handler` `name` (`True` se c'era)."""
    return _OBJECT_HANDLERS.unregister(name)


def load_builtin_handlers() -> None:
    """Importa i moduli degli handler di serie (si registrano all'import; la prima volta soltanto)."""
    from pachimud.skill import advanced_spells, builtin_handlers, conjuring, drain, object_spells, polymorph, psi, travel, utility_spells  # noqa: F401


def resolve_handler(ref: str) -> SpellHandler | None:
    """L'handler registrato come `ref`, o quello indicato da `pacchetto.modulo:funzione`; `None` (e un avviso) se non c'e'."""
    load_builtin_handlers()
    if ref in _HANDLERS:
        return _HANDLERS[ref]
    module, _, attr = ref.partition(":")
    if attr:
        try:
            return getattr(import_module(module), attr)
        except (ImportError, AttributeError):
            pass
    log.warning("Handler di magia sconosciuto: %s", ref)
    return None


def run_handler(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Esegue l'handler della magia, se ne ha uno."""
    if skill.handler and (func := resolve_handler(skill.handler)) is not None:
        func(skill, caster, target, level)


def object_handler(name: str) -> Callable[[ObjectHandler], ObjectHandler]:
    """Decoratore: registra la funzione come handler `name` per le magie lanciate su un oggetto (o su una parola, `OBJ_WORLD`)."""

    def register(func: ObjectHandler) -> ObjectHandler:
        return _OBJECT_HANDLERS.register(name, func)

    return register


def run_object_handler(skill: LoaderSkill, caster: Creature, target: Any, level: int) -> None:
    """Esegue l'`object_handler` della magia, se ne ha uno (registrato o `pacchetto.modulo:funzione`)."""
    if not skill.object_handler:
        return
    load_builtin_handlers()
    ref = skill.object_handler
    func = _OBJECT_HANDLERS.get(ref)
    if func is None and ":" in ref:
        module, _, attr = ref.partition(":")
        try:
            func = getattr(import_module(module), attr)
        except (ImportError, AttributeError):
            pass
    if func is None:
        log.warning("Handler di oggetto sconosciuto: %s", ref)
        return
    func(skill, caster, target, level)
