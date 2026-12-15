from enum import IntEnum


class ZoneResetMode(IntEnum):
    """Controls whether/when a zone's reset commands re-run."""

    NEVER = 0
    EMPTY = 1
    ALWAYS = 2
