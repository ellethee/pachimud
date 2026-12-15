"""La wilderness (manuale del giocatore 14.2 e 5.17): `posizione` e `dintorni` (`docs/wild.md`); `area` e' del nucleo e la wild vi risponde con `area_info` (`setup.py`)."""

from pachimud.api import command
from pachimud.common.helpers.numbers import is_uint
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.zone import editor
from pachimud.zone.editor import EditError
from pachimud.zone.room.enums import Direction
from pachimud.extras.wild.blocks import STEPS
from pachimud.extras.wild.query import block_of, neighbours, view_radius
from pachimud.extras.wild.schema import MAX_SIDE, LoaderWildFile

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



def _wild_file(ch: Creature, number: int) -> tuple[object, object] | None:
    """`(zona, file)` del `wild*.yaml` che definisce il blocco `number`, cercato fra le zone del mondo."""
    from pachimud.config import load_yaml

    for zone in getattr(ch.room.manager, "zones", {}).values():
        for path in zone.paths:
            for file in sorted(path.rglob("wild*.yaml")):
                if any(b.block == number for b in load_yaml(file, LoaderWildFile).blocks):
                    return zone, file
    return None


@command("wildlink", aliases=("ingressowild",), min_position=Position.STANDING)
def wildlink(character: Creature, *words: str) -> None:
    """Fa della stanza in cui sei l'ingresso della cella x,y di un blocco di wilderness (verso la direzione data, nord se manca); riscrive il `wild*.yaml`.
    usage: wildlink <blocco> <x> <y> [direzione]
    """
    ch = character
    if len(words) < 3 or not all(is_uint(w) for w in words[:3]) or not 0 <= int(words[1]) < MAX_SIDE or not 0 <= int(words[2]) < MAX_SIDE:
        ch.message(ch.t(f"{P}.wildlink.usage"))
        return
    number, x, y = (int(w) for w in words[:3])
    direction = (words[3] if len(words) > 3 else "north").upper()
    found = _wild_file(ch, number)
    if found is None:
        ch.message(ch.t(f"{P}.wildlink.no_block", block=number))
        return
    if direction not in Direction.__members__ or direction in ("UP", "DOWN"):
        ch.message(ch.t(f"{P}.wildlink.usage"))
        return
    zone, file = found
    data = editor.yaml_rt().load(file)  # type: ignore[arg-type]
    block = next(b for b in data["blocks"] if b["block"] == number)
    links = block.get("links")
    if links is None:
        links = block["links"] = type(data["blocks"])()
    entry = next((link for link in links if link["x"] == x and link["y"] == y), None)
    if entry is None:
        entry = type(block)({"x": x, "y": y})
        links.append(entry)
    entry["direction"], entry["target_vnum"] = direction, ch.room.vnum
    try:
        editor.save(file, data, LoaderWildFile)  # type: ignore[arg-type]
        ch.room.manager.reload_zone(zone)  # type: ignore[union-attr, arg-type]
    except EditError as exc:
        ch.message(ch.t(f"{P}.wildlink.invalid", error=exc.params.get("error", "")))
        return
    ch.message(ch.t(f"{P}.wildlink.done", block=number, x=x, y=y, direction=direction.lower(), vnum=ch.room.vnum))
