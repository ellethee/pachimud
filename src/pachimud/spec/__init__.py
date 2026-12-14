"""Procedure speciali di mob, oggetti e stanze: registro, catalogo e implementazioni."""

from pachimud.spec import mobs, stalls  # noqa: F401  (registra le spec dei mob)
from pachimud.spec.catalog import catalog, catalog_dict, satisfied, status
from pachimud.spec.registry import mob_special, object_special, pulse, room_event, room_special, run

__all__ = ["catalog", "catalog_dict", "mob_special", "object_special", "pulse", "room_event", "room_special", "run", "satisfied", "status"]
