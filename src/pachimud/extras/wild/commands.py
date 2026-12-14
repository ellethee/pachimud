"""La wilderness (manuale del giocatore 14.2 e 5.17): `posizione` e `dintorni` (`docs/wild.md`); `area` e' del nucleo e la wild vi risponde con `area_info` (`setup.py`)."""

from pachimud.api import command
from pachimud.character.creature import Creature
from pachimud.extras.wild.blocks import STEPS
from pachimud.extras.wild.query import block_of, neighbours, view_radius

GROUP = "wild"
GROUP_DESCRIPTION = "Wilderness"
P = f"commands.{GROUP}"


@command("location", aliases=("posizione",))
def location(character: Creature, *_: str) -> None:
    """Dove ti trovi: in wilderness il blocco e le coordinate, altrimenti la zona."""
    ch = character
    if (found := block_of(ch.room)) is None:
        zone = ch.room.zone
        ch.message(ch.t(f"{P}.location.zone", name=zone.name) if zone else ch.t(f"{P}.location.none"))
        return
    block, x, y = found
    ch.tell(ch.t(f"{P}.location.wild", name=block.model.name, block=block.number, x=x, y=y, terrain=ch.room.name))


@command("surroundings", aliases=("dintorni",))
def surroundings(character: Creature, *_: str) -> None:
    """I dintorni in wilderness: il terreno nelle quattro direzioni e le aree di gioco in vista."""
    ch = character
    if (found := block_of(ch.room)) is None:
        ch.message(ch.t(f"{P}.surroundings.not_wild"))
        return
    block, x, y = found
    lines = [ch.t(f"{P}.surroundings.header", terrain=ch.room.name)]
    around = neighbours(block, x, y)
    lines += [ch.t(f"{P}.surroundings.line", direction=ch.t(f"directions.{d.name.lower()}"), terrain=around[d]) for d in STEPS if d in around]
    for link, dx, dy in block.areas_near(x, y, view_radius(ch)):
        target = ch.room.rooms.get(link.target_vnum)
        where = [ch.t(f"{P}.surroundings.steps", count=abs(d), direction=ch.t(f"directions.{name}"))
                 for d, name in ((dy, "north" if dy < 0 else "south"), (dx, "west" if dx < 0 else "east")) if d]
        name = target.zone.name if target is not None and target.zone else target.name if target is not None else "?"
        lines.append(ch.t(f"{P}.surroundings.area", name=name, where=", ".join(where) or ch.t(f"{P}.surroundings.here")))
    ch.tell(*lines)

