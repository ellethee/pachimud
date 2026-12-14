"""Aiuti condivisi dai test di injection e delle trappole."""


from typing import Any, cast

def _take_setup(make_object, flags: list[str] | None = None, carried: bool = False, strength: int = 18):
    """(personaggio, stanza, borsa, spada nella borsa, messaggi) con la borsa in inventario o nella stanza."""
    from types import SimpleNamespace as NS

    from pachimud.character.creature import Creature
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import ContainerProto

    said: list[str] = []
    sword = make_object(vnum=2, keywords="spada", short_description="una spada", weight=10)
    bag = Object(
        ContainerProto(
            vnum=4, keywords="sacco", short_description="un sacco", long_description="x", object_type="CONTAINER", wear_flags=["TAKE"],
            weight=1, container_flags=cast(Any, flags or []),
        )
    )
    bag.contents.append(sword)
    c = Creature(name="Bo", strength=strength, dexterity=18)
    c.player = NS(t=lambda key, **kw: key, send_message=said.append)  # type: ignore[assignment]
    room = NS(is_void=False, flags=[], exits={}, extra_descriptions=[], objects_present=[] if carried else [bag], characters_present=[c], echo=lambda *a, **k: None)
    c.srv = NS(room=lambda vnum: room)  # type: ignore[assignment]
    c.current_room_vnum = 1
    if carried:
        c.inventory = [bag]
    return c, room, bag, sword, said


def _as_player(c, room, **fields):
    """Un `Character` al posto di `c` nella stessa stanza e con gli stessi canali di messaggi."""
    from pachimud.character.character import Character

    p = Character(name="Bo", **fields)
    p.player, p.srv, p.current_room_vnum = c.player, c.srv, 1  # type: ignore[assignment]
    room.characters_present[:] = [p]
    return p


def _trap(make_object, **fields):
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import TrapProto

    base = dict(vnum=30, keywords="trappola", short_description="una trappola", long_description="x", object_type="TRAP",
                wear_flags=["TAKE"], triggers=["OBJECT"], damage="pierce", level=2, charges=2)
    return Object(TrapProto(**{**base, **fields}))
