"""Le chiavi sconosciute dei YAML (`unknown-key`): i modelli ignorano i refusi, qui si segnalano con un suggerimento."""

from __future__ import annotations

import difflib
import types
import typing
from typing import Any

from pydantic import BaseModel
from pachimud.mob.schema.extra_fields import MOB_FIELDS
from pachimud.object.schema.extra_fields import OBJECT_FIELDS
from pachimud.trigger.registry import CONDITIONS

EXTENSION_PREFIXES = ("+", "-", "_", "x-", "x_")
"""Chiavi sempre lecite: `+campo`/`-campo` (estensione a strati), `_...` e `x-...` (annotazioni di chi scrive i contenuti)."""
EXTENSION_KEYS = frozenset({"extends"})


def _models(annotation: Any) -> list[type[BaseModel]]:
    """I modelli Pydantic citati da un'annotazione (dentro list, dict, Optional, Union, Annotated)."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return [annotation]
    found: list[type[BaseModel]] = []
    for arg in typing.get_args(annotation):
        if isinstance(arg, (type, types.GenericAlias)) or typing.get_origin(arg) is not None or isinstance(arg, typing.ForwardRef):
            found.extend(_models(arg))
    return found


def _is_mapping(annotation: Any) -> bool:
    """`True` se l'annotazione e' (o contiene) un dict."""
    return typing.get_origin(annotation) is dict or any(_is_mapping(a) for a in typing.get_args(annotation))


def _names(model: type[BaseModel]) -> set[str]:
    """Nomi e alias dei campi di `model`."""
    names: set[str] = set()
    for name, field in model.model_fields.items():
        names.add(name)
        names.update(a for a in (field.alias, field.validation_alias) if isinstance(a, str))
    if model.__name__ == "Condition":  # le condizioni scritte in Python (`@trigger_condition`) sono chiavi lecite di `if:`

        names.update(CONDITIONS)
    if "ext" in model.model_fields and "short_description" in model.model_fields and "object_type" in model.model_fields:  # i campi degli oggetti delle estensioni (`object_field`)
        names.update(OBJECT_FIELDS)
    if model.__name__ == "LoaderMob":  # i campi dei mob registrati da un'estensione (`mob_field`); spenta, `unknown-key` li segnala
        names.update(MOB_FIELDS)
    return names


def unknown_keys(
    models: list[type[BaseModel]], data: Any, known: frozenset[str] | set[str] = frozenset(), loc: tuple[Any, ...] = ()
) -> list[tuple[tuple[Any, ...], str, str | None]]:
    """Le chiavi di `data` che nessuno dei `models` conosce: (percorso, chiave, suggerimento o `None`). Con piu' modelli
    (unione di tipi) una chiave vale se la conosce almeno uno. `known`: chiavi in piu' ammesse (di pacchetti)."""
    if isinstance(data, list):
        return [r for i, item in enumerate(data) for r in unknown_keys(models, item, known, (*loc, i))]
    if not isinstance(data, dict) or not models:
        return []
    names = set().union(*(_names(m) for m in models))
    out: list[tuple[tuple[Any, ...], str, str | None]] = []
    for key, value in data.items():
        if not isinstance(key, str):
            continue
        if key in names:
            out += _unknown_in_value(models, key, value, known, loc)
        elif key not in EXTENSION_KEYS and key not in known and not key.startswith(EXTENSION_PREFIXES):
            close = difflib.get_close_matches(key, names, n=1)
            out.append(((*loc, key), key, close[0] if close else None))
    return out


def _unknown_in_value(
    models: list[type[BaseModel]], key: str, value: Any, known: frozenset[str] | set[str], loc: tuple[Any, ...]
) -> list[tuple[tuple[Any, ...], str, str | None]]:
    """Le chiavi sconosciute dentro `value`, il valore di un campo `key` conosciuto, secondo i modelli citati dal campo."""
    fields = [f for m in models for n, f in m.model_fields.items() if key in (n, f.alias, f.validation_alias)]
    sub = [x for f in fields for x in _models(f.annotation)]
    if any(_is_mapping(f.annotation) for f in fields) and isinstance(value, dict):  # dict[str, Modello]: le chiavi sono dati
        return [r for k, v in value.items() for r in unknown_keys(sub, v, known, (*loc, key, k))]
    return unknown_keys(sub, value, known, (*loc, key))
