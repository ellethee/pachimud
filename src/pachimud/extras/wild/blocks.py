"""I blocchi di wild a runtime: le celle diventano stanze solo quando qualcuno le chiede (`WildCells`, fornitore di `LazyRooms`)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.zone.room.enums import Direction, SectorType
from pachimud.zone.room.room import Exit, Room

from .schema import BLOCK_SIZE, LoaderWildBlock, WildLink

if TYPE_CHECKING:
    from pachimud.zone.manager import ZoneManager
    from pachimud.zone.zone import Zone

STEPS = {Direction.NORTH: (0, -1), Direction.EAST: (1, 0), Direction.SOUTH: (0, 1), Direction.WEST: (-1, 0)}
"""Le quattro direzioni in cui ci si muove in wild e di quanto cambiano `x` e `y`."""
SECTOR_SIDE = 10
"""Lato dei settori in cui si divide un blocco (5 x 5 settori da 10 x 10 celle) per `Wild.Info`."""
VIEW_RADIUS = (6, 3)
"""Mezza larghezza e mezza altezza della mappa che si vede."""
VIEW_RADIUS_WIDE = (12, 6)
"""La visuale ampliata (obiettivo di profilo AVVENTURIERO): il doppio."""


class WildBlock:
    """Un blocco di wild caricato: la griglia, la zona a cui appartiene e il gestore che ne crea le stanze."""

    def __init__(self, model: LoaderWildBlock, zone: Zone, manager: ZoneManager) -> None:
        self.model, self.zone, self.manager = model, zone, manager
        self.links: dict[tuple[int, int], list[WildLink]] = {}
        for link in model.links:
            self.links.setdefault((link.x, link.y), []).append(link)

    @property
    def number(self) -> int:
        """Il numero del blocco."""
        return self.model.block

    @property
    def width(self) -> int:
        """Celle da ovest a est."""
        return len(self.model.rows[0])

    @property
    def height(self) -> int:
        """Celle da nord a sud."""
        return len(self.model.rows)

    def vnum(self, x: int, y: int) -> int:
        """Il vnum della cella: `blocco * 100000 + x * 100 + y`."""
        return self.number * BLOCK_SIZE + x * 100 + y

    def cell(self, vnum: int) -> tuple[int, int] | None:
        """Le coordinate `(x, y)` di un vnum del blocco, o `None` se e' fuori dalla griglia."""
        x, y = divmod(vnum - self.number * BLOCK_SIZE, 100)
        return (x, y) if 0 <= x < self.width and 0 <= y < self.height else None

    def symbol(self, x: int, y: int) -> str:
        """Il simbolo della mappa: `@` se la cella e' un'area di gioco, altrimenti quello del terreno; spazio fuori griglia."""
        if not (0 <= x < self.width and 0 <= y < self.height):
            return " "
        return "@" if (x, y) in self.links else self.model.rows[y][x]

    def make_room(self, x: int, y: int) -> Room:
        """La stanza della cella: nome, settore e flag del terreno, quattro uscite verso le celle vicine e quelle degli ingressi."""
        terrain = self.model.terrains[self.model.rows[y][x]]
        links = self.links.get((x, y), [])
        room = Room(
            vnum=self.vnum(x, y), zone_id=self.zone.vnum, name=terrain.name, sector_type=SectorType[terrain.sector_type], flags=list(terrain.flags),
            description="\n".join(filter(None, [terrain.description.rstrip(), *(link.description.rstrip() for link in links)])),
            zone=self.zone, manager=self.manager, ext={"wild": (self.number, x, y)},
        )
        for direction, (dx, dy) in STEPS.items():
            if self.symbol(x + dx, y + dy) != " ":
                room.exits[direction] = Exit(direction=direction, target_vnum=self.vnum(x + dx, y + dy), room=room, is_open=True)
        for link in links:  # un ingresso prende il posto della cella vicina in quella direzione
            direction = Direction[link.direction]
            room.exits[direction] = Exit(direction=direction, target_vnum=link.target_vnum, room=room, is_open=True)
        return room

    def render(self, x: int, y: int, radius: tuple[int, int] = VIEW_RADIUS) -> list[str]:
        """La mappa attorno a `x`,`y`: una riga per `y`, `X` al centro, `@` sulle aree, spazi fuori dal blocco."""
        rx, ry = radius
        lines = ["".join("X" if (cx, cy) == (x, y) else self.symbol(cx, cy) for cx in range(x - rx, x + rx + 1)) for cy in range(y - ry, y + ry + 1)]
        return [line.rstrip() for line in lines]

    def info(self, x: int, y: int) -> tuple[int, int]:
        """`(settore, numero)` di `Wild.Info`: il settore da 10 x 10 celle (1-25, per righe) e la cella al suo interno (1-100, per righe)."""
        per_row = -(-self.width // SECTOR_SIDE)
        sector = (y // SECTOR_SIDE) * per_row + x // SECTOR_SIDE + 1
        return sector, (y % SECTOR_SIDE) * SECTOR_SIDE + x % SECTOR_SIDE + 1

    def areas_near(self, x: int, y: int, radius: tuple[int, int] = VIEW_RADIUS) -> list[tuple[WildLink, int, int]]:
        """Gli ingressi entro la visuale, con lo scarto `dx`, `dy` da `x`,`y`, dal piu' vicino."""
        found = [(link, link.x - x, link.y - y) for link in self.model.links if abs(link.x - x) <= radius[0] and abs(link.y - y) <= radius[1]]
        return sorted(found, key=lambda t: abs(t[1]) + abs(t[2]))


class WildCells:
    """I blocchi di wild di un `ZoneManager` e il fornitore che ne crea le celle: lo registra `LazyRooms.providers` (`rooms[v]`, `rooms.get(v)`, `v in rooms`);
    la cella creata resta in memoria (shortcut: nessuno scarico delle celle vuote; al massimo 2.500 a blocco)."""

    def __init__(self) -> None:
        self.blocks: dict[int, WildBlock] = {}

    def __call__(self, vnum: int) -> Room | None:
        """La stanza della cella `vnum`, creata se serve; `None` se non e' di nessun blocco."""
        if (block := self.blocks.get(vnum // BLOCK_SIZE)) is None or (cell := block.cell(vnum)) is None:
            return None
        room = block.make_room(*cell)
        block.zone.rooms[vnum] = room
        return room


def cells_of(rooms: Any) -> WildCells:
    """Il `WildCells` delle stanze di un manager (lo crea e lo registra come fornitore la prima volta)."""
    if (cells := rooms.ext.get("wild")) is None:
        cells = rooms.ext["wild"] = WildCells()
        rooms.providers.append(cells)
    return cells
