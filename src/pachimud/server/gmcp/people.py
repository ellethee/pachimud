"""`Room.Players` (standard IRE): i giocatori che `viewer` vede nella stanza, oltre a se' stesso. I mostri e i cadaveri stanno in `Char.Items` `room`.

`Room.Players [{name, fullname}]` intero la prima volta e a ogni `Room.Players.Get`; poi `Room.AddPlayer {name, fullname}` e `Room.RemovePlayer "name"`
(un giocatore che cambia titolo si toglie e si rimette)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.zone.room.room import can_see

from .keyed import LISTS, Rows, diff

if TYPE_CHECKING:
    from pachimud.server.player import Player


def player_rows(player: Player) -> Rows:
    """I giocatori della stanza di `player` che il suo personaggio vede, per nome."""
    me = player.character
    if me.room.is_void:
        return {}
    return {c.name: {"name": c.name, "fullname": f"{c.name} {getattr(c, 'title', '')}".strip()}
            for c in me.room.characters_present if not c.is_mob and c is not me and can_see(me, c)}


def send_players(player: Player, force: bool = False) -> None:
    """La lista intera (la prima volta o con `force`) o chi e' arrivato e chi e' partito dall'ultimo invio."""
    rows = player_rows(player)
    old = player.gmcp_sent.get("Room.Players")
    player.gmcp_sent["Room.Players"] = rows
    if old is None or force:
        player.send_gmcp("Room.Players", list(rows.values()), force=True)
        return
    added, updated, removed = diff(old, rows)
    for row in [*removed, *updated]:
        player.send_gmcp("Room.RemovePlayer", row["name"], force=True)
    for row in [*updated, *added]:
        player.send_gmcp("Room.AddPlayer", row, force=True)


LISTS["Room.Players"] = send_players
