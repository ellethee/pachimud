"""Il registro comune dei punti di estensione: ogni decoratore (`@spell_handler`, `@mob_special`, `@command`, le regole di `hooks.py`...)
scrive in un `Registry`, un dizionario `chiave -> voce` che, creato, si iscrive da se' in `REGISTRIES` col nome del decoratore.

`pachimud.registries` li fotografa, li ripristina e li pulisce tutti insieme passando da qui, senza conoscerli uno per uno. Il modulo
d'origine di una voce e' quello della funzione o della classe registrata (il nome, per un modulo registrato con `model_module`)."""

from __future__ import annotations

from importlib import import_module
from typing import Any


class Registry[K, V](dict[K, V]):
    """Un registro: `chiave -> voce`, nell'ordine di registrazione. La stessa chiave sostituisce la voce, cosi' registrare di nuovo (la ricarica
    di un'estensione) non duplica. Si usa come un dizionario; le sottoclassi cambiano `remove` (cio' che va tolto insieme alla voce) o, per i
    registri che non tengono una voce per chiave, la fotografia e la pulizia."""

    def __init__(self, name: str) -> None:
        """Crea il registro `name` e lo iscrive in `REGISTRIES` (un modulo ricaricato rimpiazza il suo, allo stesso posto)."""
        super().__init__()
        self.name = name
        REGISTRIES[name] = self

    def register(self, key: K, value: V) -> V:
        """Mette `value` sotto `key` (sostituisce quella che c'era) e lo ritorna."""
        self[key] = value
        return value

    def add[F](self: Registry[str, F], fn: F) -> F:
        """Decoratore: registra `fn` sotto `modulo.nome` (i registri di regole, dove la chiave serve solo a non registrare due volte la stessa funzione)."""
        return self.register(key_of(fn), fn)

    def unregister(self, key: K) -> bool:
        """Toglie `key` (`True` se c'era): gli `unregister_*` dell'API."""
        return self.pop(key, None) is not None

    def remove(self, key: K) -> None:
        """Toglie `key` per `unregister_module` e `isolated`; una sottoclasse toglie anche cio' che dipende dalla voce."""
        self.pop(key, None)

    def snapshot(self) -> Any:
        """La copia del registro da dare a `restore` o a `revert`."""
        return dict(self)

    def restore(self, saved: Any) -> None:
        """Rimette il registro com'era nella fotografia `saved`, nello stesso ordine."""
        self.clear()
        self.update(saved)

    def unregister_module(self, prefix: str) -> int:
        """Toglie le voci definite nel modulo `prefix` o nei suoi sottomoduli; ritorna quante."""
        keys = [k for k, v in self.items() if in_module(module_of(v), prefix)]
        for key in keys:
            self.remove(key)
        return len(keys)

    def revert(self, saved: Any) -> None:
        """La fine di `isolated`: toglie le voci nuove di codice che non e' di `pachimud` e rimette quelle di `saved` sostituite nel frattempo."""
        for key in [k for k, v in self.items() if k not in saved and not in_module(module_of(v), "pachimud")]:
            self.remove(key)
        self.update({k: v for k, v in saved.items() if self.get(k) is not v})


REGISTRIES: dict[str, Registry[Any, Any]] = {}
"""Tutti i registri per nome, nell'ordine in cui sono stati creati (l'ordine di import dei loro moduli)."""


def resolve_ref(registry: dict[str, Any], ref: str) -> Any | None:
    """Il valore registrato come `ref`, o quello indicato da `pacchetto.modulo:funzione`; `None` se non c'e' (nessun avviso)."""
    if ref in registry:
        return registry[ref]
    module, _, attr = ref.partition(":")
    if attr:
        try:
            return getattr(import_module(module), attr)
        except (ImportError, AttributeError):
            pass
    return None


def key_of(fn: Any) -> str:
    """La chiave di una funzione registrata per se stessa: `modulo.nome` (stesso modulo e nome: la ricarica sostituisce, non duplica)."""
    return f"{fn.__module__}.{fn.__qualname__}"


def module_of(value: Any) -> str:
    """Il modulo in cui e' definita una voce (funzione o classe); per un modulo registrato (`model_module`) il suo nome."""
    return getattr(value, "__module__", "") or getattr(value, "__name__", "") or ""


def in_module(module: str, prefix: str) -> bool:
    """`module` e' `prefix` o un suo sottomodulo."""
    return module == prefix or module.startswith(prefix + ".")
