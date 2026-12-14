from enum import IntEnum


class ZoneCommandType(IntEnum):
    """A zone reset command, named after ROM's M/O/G/E/P/D/R letters (`reset_data`,
    `db.c::load_resets`) - not tbaMUD's, which reuses the same letters with different meaning."""

    LOAD_MOB = 0
    LOAD_OBJECT = 1
    GIVE_OBJECT = 2
    EQUIP_OBJECT = 3
    PUT_OBJECT = 4
    SET_DOOR_STATE = 5
    RANDOMIZE_EXITS = 6
    """ROM's 'R': shuffles which exit leads where among the room's existing doors, for
    maze-like areas (`db.c` case 'R'). Distinct from tbaMUD's 'R', which removes an object
    from a room before other resets run - not ported here."""


class ZoneResetMode(IntEnum):
    """Controls whether/when a zone's reset commands re-run."""

    NEVER = 0
    EMPTY = 1
    ALWAYS = 2
