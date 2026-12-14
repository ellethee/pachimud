from enum import IntEnum
from typing import Literal


class Sex(IntEnum):
    """Grammatical/biological sex of a mob prototype."""

    NEUTRAL = 0
    MALE = 1
    FEMALE = 2
    BOTH = 3


class Position(IntEnum):
    """Position or posture of a mob."""

    DEAD = 0
    MORTALLY_WOUNDED = 1
    INCAPACITATED = 2
    STUNNED = 3
    SLEEPING = 4
    RESTING = 5
    SITTING = 6
    FIGHTING = 7
    STANDING = 8
    MOUNTED = 9


PositionName = Literal["DEAD", "MORTALLY_WOUNDED", "INCAPACITATED", "STUNNED", "SLEEPING", "RESTING", "SITTING", "FIGHTING", "STANDING", "MOUNTED"]
"""I nomi di `Position` ammessi nei YAML (`min_position` dei comandi, `position` dei comandi e delle azioni delle skill)."""
