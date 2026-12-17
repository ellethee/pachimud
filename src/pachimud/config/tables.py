"""Cataloghi di dati del nucleo in `definitions/tables/<nome>.yaml` (flag, obiettivi, spec_proc, equipaggiamento, tipi d'attacco), letti a
strati come tutte le definizioni (nucleo, estensioni con `definitions_path`, `definition_path`, `extra_definition_paths`).

Il modulo che usa un catalogo lo registra con `register(nome, modello, installa)`: il file `tables/<nome>.yaml` di ogni strato si fonde
sopra quello prima, il risultato si valida col modello Pydantic e `installa` lo copia nelle strutture del modulo (dizionari e liste
aggiornati sul posto: chi li ha importati vede i valori nuovi). Si legge alla registrazione (strato di serie), all'avvio del server e alla
ricarica (`apply_tables`), mai a ogni uso.

Regola di fusione, uguale per tutti i cataloghi (`deep_merge`, la stessa di classi e razze):

- in una sezione a mappa (i flag di `room:`, `objectives:`, `keywords:`...) una chiave nuova aggiunge la voce in coda, una chiave che c'e'
  gia' la ridefinisce campo per campo (i campi non scritti restano) e `-chiave: ~` la toglie;
- una lista (`chain:`, `locations:`...) si sostituisce intera; `+lista: [...]` aggiunge in coda gli elementi che mancano e `-lista: [...]`
  toglie quelli dati (vale anche per i campi lista di una voce: `+aliases`)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any, TypeVar

import yaml
from pydantic import BaseModel

from .layers import deep_merge
from .paths import PACKAGED_DEFINITIONS
from .yaml_loader import YamlLoader

SUBDIR = "tables"
"""La cartella dei file, dentro ogni strato di contenuti."""

MODELS: dict[str, type[BaseModel]] = {}
"""I cataloghi registrati: nome -> modello del file (per `validate` e `pachimud json-schema`)."""
_installers: dict[str, list[Callable[[Any], None]]] = {}
_roots: list[Path] = [PACKAGED_DEFINITIONS]
_bases: dict[str, list[Path]] = {}
"""Per i cataloghi delle estensioni, la cartella che ne porta i valori di serie: vale come primo strato anche se non e' fra quelli applicati."""
M = TypeVar("M", bound=BaseModel)


def files(name: str, roots: Iterable[Path]) -> list[Path]:
    """I file `tables/<name>.yaml` degli strati che lo hanno, in ordine."""
    return [path for root in roots if (path := root / SUBDIR / f"{name}.yaml").is_file()]


def parse(path: Path) -> Any:
    """Il YAML di un file (in cache finche' il file non cambia)."""
    return _parsed(str(path), path.stat().st_mtime_ns)


@lru_cache(maxsize=64)
def _parsed(path: str, _mtime_ns: int) -> Any:
    """`parse` in cache per (percorso, data di modifica): i test e `validate` riapplicano gli strati spesso."""
    return yaml.load(Path(path).read_text(encoding="utf-8"), Loader=YamlLoader) or {}  # noqa: S506 - il lettore e' quello sicuro


def read(name: str, roots: Iterable[Path]) -> dict[str, Any]:
    """Il catalogo `name` fuso da tutti gli strati, non ancora validato."""
    data: dict[str, Any] = {}
    base = _bases.get(name, [])
    for path in files(name, [*base, *(r for r in roots if Path(r).resolve() not in base)]):
        layer = parse(path)
        if not isinstance(layer, dict):
            raise ValueError(f"{path}: atteso un elenco di sezioni (chiave: valore)")
        data = deep_merge(data, layer)
    return data


def register(name: str, model: type[BaseModel], install: Callable[[Any], None]) -> None:
    """Registra il catalogo `name` (il file `tables/<name>.yaml`) e lo installa subito con gli strati correnti. Piu' moduli possono
    registrare lo stesso nome con lo stesso modello: ognuno riceve il catalogo validato."""
    MODELS[name] = model
    _installers.setdefault(name, []).append(install)
    install(model.model_validate(read(name, _roots)))


def settings(name: str, model: type[M], definitions_path: Path) -> M:
    """I numeri di gioco di un'estensione: registra il catalogo `name`, con i valori di serie in `<definitions_path>/tables/<name>.yaml`,
    e ritorna l'istanza in vigore, aggiornata sul posto a ogni `apply_tables` (un mondo cambia i valori con un suo `tables/<name>.yaml`)."""
    _bases[name] = [Path(definitions_path).resolve()]
    current = model.model_validate(read(name, []))

    def install(value: M) -> None:
        """Copia i valori nuovi nell'istanza che l'estensione tiene."""
        for field in model.model_fields:
            setattr(current, field, getattr(value, field))

    _installers.pop(name, None)  # il modulo ricaricato sostituisce il suo, non ne aggiunge un altro
    register(name, model, install)
    return current


def apply_tables(roots: Iterable[Path] | None = None) -> None:
    """Rilegge tutti i cataloghi dagli strati `roots` (default: solo quello di serie) e li installa. Tutto o niente: se un file non va
    bene l'errore sale e restano i valori di prima."""
    global _roots
    new_roots = list(roots) if roots is not None else [PACKAGED_DEFINITIONS]
    built = {name: model.model_validate(read(name, new_roots)) for name, model in MODELS.items()}
    _roots = new_roots
    for name, value in built.items():
        for install in _installers[name]:
            install(value)


def current_roots() -> list[Path]:
    """Gli strati dell'ultima applicazione."""
    return list(_roots)


@contextmanager
def trial(roots: Iterable[Path], on_error: Callable[[Exception], None] | None = None) -> Iterator[None]:
    """Applica `roots` per la durata del blocco (per `validate`), poi torna agli strati di prima. Con `on_error` un catalogo che non si
    legge non ferma nulla: l'errore va li' e restano i valori di prima."""
    before = current_roots()
    try:
        apply_tables(roots)
    except Exception as exc:
        if on_error is None:
            raise
        on_error(exc)
    try:
        yield
    finally:
        apply_tables(before)
