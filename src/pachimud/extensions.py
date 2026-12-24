"""Estensioni in Python: moduli indicati in `extensions` di `pachimud.yaml` e gli entry point `pachimud.extensions`.

Un'estensione e' un modulo (o un pacchetto) che, importato, registra i suoi comandi, handler e spec con i decoratori di
`pachimud.api`. Puo' anche portare con se' i suoi contenuti YAML e il suo codice:

- attributo `definitions_path` del modulo: una cartella (o una lista) di contenuti, nello stesso formato di `definition_path`; il
  caricatore la aggiunge da solo agli strati (dopo quelli di serie, prima di `definition_path` ed `extra_definition_paths`);
  puo' essere anche una funzione senza argomenti che la ritorna;
- `extensions: ["/percorso/della/cartella:modulo"]`: il percorso (assoluto, o relativo alla cartella da cui parte il server) si
  aggiunge a `sys.path` prima dell'import, cosi' non serve `PYTHONPATH`;
- funzione `register()` del modulo, se c'e', chiamata dopo l'import."""

import importlib
import sys
from collections.abc import Iterable
from importlib.metadata import EntryPoint, entry_points
from logging import getLogger
from pathlib import Path
from types import ModuleType
from typing import Any
from pachimud import hooks, registries

log = getLogger(__name__)

ENTRY_POINT_GROUP = "pachimud.extensions"


def _import(spec: str) -> ModuleType:
    """Importa `modulo` oppure `percorso:modulo` (il percorso entra in `sys.path`, una volta sola)."""
    path, sep, name = spec.rpartition(":")
    if not sep:
        return importlib.import_module(spec)
    folder = str(Path(path).expanduser().resolve())
    if folder not in sys.path:
        sys.path.insert(0, folder)
        importlib.invalidate_caches()
    return importlib.import_module(name)


def _entry_points() -> list[EntryPoint]:
    """Gli entry point `pachimud.extensions` dei pacchetti installati."""
    return list(entry_points(group=ENTRY_POINT_GROUP))


def module_names(modules: Iterable[str]) -> list[str]:
    """I nomi dei moduli di `modules` (senza il percorso) e degli entry point: quelli che le estensioni definiscono."""
    return [*(m.rpartition(":")[2] for m in modules), *(e.module for e in _entry_points())]


def load_extensions(modules: list[str]) -> list[str]:
    """Importa i moduli di `modules` (`modulo` o `percorso:modulo`) e quelli degli entry point `pachimud.extensions` (pacchetti installati).

    Importare un modulo basta a registrare i suoi comandi (`@command`); se ha una funzione `register()` viene chiamata.
    Ritorna i nomi caricati. Un modulo che non si importa solleva l'errore: meglio non partire che partire senza."""
    loaded = []
    for name in modules:
        _register(_import(name))
        loaded.append(name)
    for entry in _entry_points():
        _register(entry.load())
        loaded.append(entry.name)
    for name in loaded:
        log.info("Estensione caricata: %s", name)
    return loaded


def definitions_paths(modules: Iterable[str]) -> list[Path]:
    """Le cartelle di contenuti dichiarate (`definitions_path`) dalle estensioni di `modules` e dagli entry point, in ordine.

    Importa i moduli (come `load_extensions`, ma senza chiamare `register()`); un'estensione che non si importa e' saltata e
    loggata: l'errore vero lo da' `load_extensions` all'avvio e `validate` come `extension-load`."""
    found: list[Path] = []
    targets: list[tuple[str, Any]] = []
    for name in modules:
        try:
            targets.append((name, _import(name)))
        except Exception as exc:  # noqa: BLE001 - un'estensione che non si importa non ferma le altre
            log.warning("Estensione %s: import non riuscito (%s: %s)", name, type(exc).__name__, exc)
    for entry in _entry_points():
        try:
            targets.append((entry.name, entry.load()))
        except Exception as exc:  # noqa: BLE001 - un'estensione che non si importa non ferma le altre
            log.warning("Estensione %s: import non riuscito (%s: %s)", entry.name, type(exc).__name__, exc)
    for name, target in targets:
        value: Any = getattr(target, "definitions_path", None)
        if value is None and callable(target):  # entry point che punta a una funzione: gli attributi stanno nel suo modulo
            value = getattr(sys.modules.get(getattr(target, "__module__", "")), "definitions_path", None)
        value = value() if callable(value) else value
        for item in [value] if isinstance(value, (str, Path)) else value or []:
            if (folder := Path(item)).is_dir():
                if folder not in found:  # `classic` comprende `base`: elencarli tutti e due non carica lo strato due volte
                    found.append(folder)
            else:
                log.warning("Estensione %s: definitions_path %s non e' una cartella", name, item)
    return found


def reload_extensions(modules: list[str]) -> list[str]:
    """Ricarica a caldo il codice delle estensioni: toglie le loro registrazioni, le reimporta da capo e riregistra. Tutto o niente:
    se qualcosa fallisce restano registri e moduli di prima e l'errore sale.

    shortcut: i personaggi e gli oggetti vivi tengono le classi che il vecchio codice aveva definito; una registrazione che il nuovo
    codice non ripete sparisce (non e' piu' nel modulo), ma i moduli di PachiMud e le librerie importate dall'estensione non si ricaricano."""

    importlib.invalidate_caches()
    names = list(dict.fromkeys(module_names(modules)))

    def mine(key: str) -> bool:
        # i moduli dei modelli non si ricaricano: ridefinirebbero le tabelle su `Base.metadata`
        return any(key == n or key.startswith(n + ".") for n in names) and key not in hooks.MODEL_MODULES

    snap = registries.snapshot()
    old = {k: v for k, v in sys.modules.items() if mine(k)}
    try:
        for name in names:
            registries.unregister_module(name)
        for key in old:
            del sys.modules[key]
        return load_extensions(modules)
    except BaseException:
        registries.restore(snap)
        for key in [k for k in sys.modules if mine(k)]:
            del sys.modules[key]
        sys.modules.update(old)
        raise


def _register(target: object) -> None:
    """Chiama `register()` del modulo, o l'oggetto stesso se e' una funzione."""
    register = target if callable(target) else getattr(target, "register", None)
    if callable(register):
        register()
