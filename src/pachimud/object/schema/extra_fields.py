"""Campi in piu' dei prototipi degli oggetti, registrati dalle estensioni (`pachimud.api.object_field`).

Come `mob/schema/extra_fields.py`: un'estensione (es. `pachimud.extras.market`) registra `nome -> modello Pydantic`; il campo scritto nel YAML dell'oggetto
(`market: {role: 2}`) viene validato col modello e finisce in `proto.ext[nome]` (il prototipo e' `Object.proto`). Spento, il campo e' una chiave sconosciuta
(`validate`: `unknown-key`) e il caricamento non lo accetta."""

from pydantic import BaseModel

from pachimud.common.registry import Registry

OBJECT_FIELDS: Registry[str, type[BaseModel]] = Registry("object_field")
"""Nome del campo YAML -> modello con cui si valida."""


def object_field(name: str, model: type[BaseModel]) -> None:
    """Registra il campo `name` degli oggetti, validato con `model` (stesso nome: sostituisce)."""
    OBJECT_FIELDS.register(name, model)


def unregister_object_field(name: str) -> None:
    """Toglie il campo `name` (ricarica delle estensioni, test)."""
    OBJECT_FIELDS.unregister(name)
