"""Il test di un flag di stanza (o di mob), valido anche per le stanze finte dei test (basta un attributo `flags`)."""

from typing import Any
from pachimud.content.flags import ANY_ALIASES


NO_TELEPORT = frozenset({"PRIVATE", "TUNNEL", "NO_SUMMON", "NO_MAGIC"})
"""Stanze dove un teletrasporto casuale (trappola, spell) non porta."""


def canonical_flag(name: str) -> str:
    """Il nome canonico di un flag: maiuscolo, con `_` al posto di `-` e degli spazi, e senza alias."""
    flag = name.strip().upper().replace("-", "_").replace(" ", "_")
    return ANY_ALIASES.get(flag, flag)


def room_has_flag(room: Any, flag: str) -> bool:
    """`room` ha il flag `flag` (nome canonico; minuscole, `-` e alias nei YAML valgono lo stesso)."""
    return any(canonical_flag(f) == flag for f in getattr(room, "flags", ()))
