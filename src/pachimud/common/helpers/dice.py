"""Notazione dei dadi ROM/Diku `XdY+Z`."""

import random


def parse_dice(text: str) -> tuple[int, int, int]:
    """Spezza una notazione `XdY+Z` (gia' validata dal loader) in (count, size, bonus)."""
    count_part, rest = text.split("d", 1)
    size_part, bonus_part = rest.split("+", 1)
    return int(count_part), int(size_part), int(bonus_part)


def roll(count: int, size: int, bonus: int = 0) -> int:
    """Tira `count` dadi a `size` facce e somma `bonus`."""
    return sum(random.randint(1, size) for _ in range(count)) + bonus
