"""Campi in piu' dei prototipi dei mob, registrati dalle estensioni (`pachimud.api.mob_field`).

Il nucleo non conosce i campi: un'estensione (es. `pachimud.extras.mercenary`) registra `nome -> modello Pydantic`; il campo scritto nel
YAML del mob (`mercenary: {cost: 10}`) viene validato col modello e finisce in `Mob.ext[nome]`. Un campo che nessuna estensione
registra e' ignorato dal gioco e `pachimud validate` lo segnala (`mob-field-unknown`)."""

from pydantic import BaseModel

from pachimud.common.registry import Registry

MOB_FIELDS: Registry[str, type[BaseModel]] = Registry("mob_field")
"""Nome del campo YAML -> modello con cui si valida."""


def mob_field(name: str, model: type[BaseModel]) -> None:
    """Registra il campo `name` dei mob, validato con `model` (stesso nome: sostituisce)."""
    MOB_FIELDS.register(name, model)


def unregister_mob_field(name: str) -> None:
    """Toglie il campo `name` (ricarica delle estensioni, test)."""
    MOB_FIELDS.unregister(name)
