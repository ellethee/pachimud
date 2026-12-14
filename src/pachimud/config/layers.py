"""Contenuti a strati: piu' cartelle `definitions` applicate in ordine, per estendere o sostituire elementi per id."""

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import yaml

from .yaml_loader import YamlLoader


def deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """`patch` sopra `base`: i dizionari si fondono campo per campo, tutto il resto (liste comprese) lo sostituisce.
    Una chiave `+campo` aggiunge elementi alla lista `campo` di `base` (senza doppioni), `-campo` ne toglie; `-campo: ~` (vuoto) toglie
    il campo intero (una voce di un catalogo, `definitions/tables/`)."""
    merged = dict(base)
    for key, value in patch.items():
        if isinstance(key, str) and key[:1] == "-" and key[1:] and value is None:
            merged.pop(key[1:], None)
        elif isinstance(key, str) and key[:1] in ("+", "-") and key[1:]:
            current = list(merged.get(key[1:]) or [])
            extra = value if isinstance(value, list) else [value]
            merged[key[1:]] = [*current, *(v for v in extra if v not in current)] if key[0] == "+" else [v for v in current if v not in extra]
        elif isinstance(value, dict):  # anche senza base: le chiavi `+campo`/`-campo` piu' in basso si risolvono comunque
            merged[key] = deep_merge(merged[key] if isinstance(merged.get(key), dict) else {}, value)
        else:
            merged[key] = value
    return merged


def load_layered(
    roots: Iterable[Path],
    subdir: str,
    id_key: str,
    pattern: str = "*.yaml",
    skip_dotted: bool = False,
    on_error: Callable[[Path, Exception], None] | None = None,
    origins: dict[str, Path] | None = None,
) -> dict[str, dict[str, Any]]:
    """Legge `<root>/<subdir>/<pattern>` di ogni cartella, in ordine, e ritorna un dizionario per `id_key`.

    Un elemento con lo stesso id di uno gia' letto lo sostituisce. Se ha `extends: <id>` si fonde invece sopra
    quell'elemento (il suo o un altro: la copia nuova prende l'id del file); `extends` non resta nei dati.
    Con `skip_dotted` un file con un punto nel nome (`sneak.fr.yaml`, una traduzione) non e' un elemento.
    Con `on_error` un file errato (YAML rotto, id mancante, `extends` sconosciuto) non ferma la lettura: `on_error(percorso,
    eccezione)` lo segnala e si passa al successivo (la validazione dei contenuti li raccoglie tutti). `origins`, se dato, si
    riempie col file che ha definito per ultimo ogni id."""
    items: dict[str, dict[str, Any]] = {}
    for root in roots:
        for path in sorted((root / subdir).glob(pattern)):
            if skip_dotted and "." in path.stem:
                continue
            try:
                with open(path, encoding="utf-8") as file:
                    data = yaml.load(file, Loader=YamlLoader) or {}  # noqa: S506 - il lettore e' quello sicuro
                if not isinstance(data, dict):
                    raise ValueError(f"{path}: atteso un elenco di campi (chiave: valore)")
                if base_id := data.pop("extends", None):
                    if base_id not in items:
                        raise ValueError(f"{path}: extends '{base_id}', che non e' definito")
                    data = deep_merge(items[base_id], data)
                else:
                    data = deep_merge({}, data)  # risolve anche le chiavi `+campo`/`-campo` senza base
                items[data[id_key]] = data
                if origins is not None:
                    origins[data[id_key]] = path
            except Exception as exc:
                if on_error is None:
                    raise
                on_error(path, exc)
    return items
