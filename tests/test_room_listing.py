"""L'elenco degli oggetti di una stanza."""

from fakes import NS as SimpleNamespace
from typing import Any

from pachimud.config.schema.pachimud import PachimudConfig
from pachimud.object.object import make_corpse_object
from pachimud.zone.room.room import Room
from pachimud.zone.zone import Zone
from test_combat import mob


def test_corpses_of_different_victims_are_not_grouped(fake_world: Any) -> None:
    """I cadaveri hanno lo stesso vnum: si raggruppano solo quelli con lo stesso nome."""
    world, _, _ = fake_world
    manager = SimpleNamespace(cfg=PachimudConfig(start_room=1))
    room = Room(vnum=1, name="Piazza", zone=Zone(name="Z", vnum=7), manager=manager)
    viewer = mob(world, room)
    room.objects_present.extend(make_corpse_object(name, "x", 5) for name in ("Anna", "un topo", "un topo"))
    text = room.show(viewer)
    assert text.count("room.object.single") == 1 and text.count("room.object.multiple") == 1  # il mondo finto rende le chiavi
