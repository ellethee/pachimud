"""Il caricamento dei modelli: i moduli del nucleo e quelli che le estensioni hanno dichiarato (`pachimud.api.model_module`)."""

import importlib

from pachimud.database.base import Base
from pachimud.hooks import MODEL_MODULES

CORE_MODEL_MODULES = (
    "pachimud.account.models",
    "pachimud.character.models",
    "pachimud.messages.models",
    "pachimud.zone.room.models",
)
"""Le tabelle del nucleo, sempre presenti."""


def load_models() -> None:
    """Registra su `Base.metadata` le tabelle del nucleo (le estensioni caricate hanno gia' registrato le loro)."""
    for name in CORE_MODEL_MODULES:
        importlib.import_module(name)


def extension_tables() -> list[str]:
    """Nomi delle tabelle dei modelli dichiarati dalle estensioni con `model_module` (non `ext_*`), nell'ordine delle dipendenze."""
    mods = [m.__name__ for m in MODEL_MODULES.values()]
    mine = {m.class_.__tablename__ for m in Base.registry.mappers if any(m.class_.__module__ == n or m.class_.__module__.startswith(n + ".") for n in mods)}
    return [t.name for t in Base.metadata.sorted_tables if t.name in mine]
