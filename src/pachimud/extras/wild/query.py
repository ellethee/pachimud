"""Domande sulla wild per i comandi, la mappa e il GMCP: dove sono, quanto vedo, cosa c'e' attorno."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.zone.room.enums import Direction

from .blocks import STEPS, VIEW_RADIUS, VIEW_RADIUS_WIDE, WildBlock
from pachimud.objectives import service

if TYPE_CHECKING:
    from pachimud.zone.room.room import Room


def block_of(room: Room) -> tuple[WildBlock, int, int] | None:
    """Il blocco di wild di una stanza e le sue coordinate `x`, `y`; `None` se non e' una cella di wild."""
    if (wild := room.ext.get("wild")) is None:
        return None
    number, x, y = wild
    return room.manager.rooms.ext["wild"].blocks[number], x, y


def view_radius(ch: Any) -> tuple[int, int]:
    """La visuale in wild: ampliata per chi ha completato l'obiettivo di profilo AVVENTURIERO."""

    account = service.account_of(ch)
    return VIEW_RADIUS_WIDE if account is not None and "avventuriero" in service.data(account)["done"] else VIEW_RADIUS


def neighbours(block: WildBlock, x: int, y: int) -> dict[Direction, str]:
    """Il nome del terreno nelle quattro direzioni (assenti quelle fuori dal blocco)."""
    out: dict[Direction, str] = {}
    for direction, (dx, dy) in STEPS.items():
        if (found := block.locate(x + dx, y + dy)) is not None:
            other, ox, oy = found
            terrain = other.model.terrains.get(other.model.rows[oy][ox])
            out[direction] = terrain.name if terrain else "?"
    return out


def gmcp_info(room: Room) -> dict[str, Any]:
    """`Wild.Info`: `in_wild` e, in wilderness, `sector` (il quadrato di 10 x 10 celle del blocco, 1-25 per righe) e `cell` (la cella al suo interno, 1-100)."""
    found = block_of(room)
    if found is None:
        return {"in_wild": False}
    sector, cell = found[0].info(found[1], found[2])
    return {"in_wild": True, "sector": sector, "cell": cell}
