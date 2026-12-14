from enum import IntEnum


class SectorType(IntEnum):
    """Terrain type of a room; affects movement cost and light rules."""

    INSIDE = 0
    CITY = 1
    FIELD = 2
    FOREST = 3
    HILLS = 4
    MOUNTAIN = 5
    WATER_SWIM = 6
    WATER_NOSWIM = 7
    FLYING = 8
    UNDERWATER = 9
    DESERT = 10
    TREE = 11
    DARKCITY = 12
    CLOUD = 13
    """Nuvola: ci si arriva, ma senza volo si cade nella stanza sotto."""
    TUNDRA = 14
    FORTRESS = 15
    ICE_WATER = 16
    """Acqua ghiacciata: acqua non bevibile, si cammina sul ghiaccio."""
    BEACH = 17
    JUNGLE = 18
    ROAD = 19
    """Strada: costa come la citta'."""


class Direction(IntEnum):
    """One of a room's up-to-six exits."""

    NORTH = 0
    EAST = 1
    SOUTH = 2
    WEST = 3
    UP = 4
    DOWN = 5

    @property
    def opposite(self) -> "Direction":
        """La direzione opposta (nord-sud, est-ovest, su-giu')."""
        return Direction(self + 2 if self in (0, 1) else self - 2 if self in (2, 3) else 9 - self)


class DoorFlag(IntEnum):
    """Whether an exit has a door and how it can be manipulated."""

    NONE = 0
    CLOSABLE = 1
    PICKPROOF = 2
