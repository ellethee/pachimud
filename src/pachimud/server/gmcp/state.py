"""I pacchetti di stato: ciascuno ha un nome e una funzione `fn(player) -> dati` (o `None` se adesso non c'e' niente da dire).

Il giro periodico (`sync.sync`) li manda a chi li ha chiesti, solo se cambiano, e `<Pacchetto>.Get` (`generic_routes`) li rimanda su richiesta."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable

from pydantic import BaseModel

from . import combat, comm, group, payloads

if TYPE_CHECKING:
    from pachimud.server.player import Player


def _dump(model: BaseModel) -> dict[str, Any]:
    """Il modello come lo si manda: JSON, con i nomi dei campi come sono nel protocollo (`class`, `str`...)."""
    return model.model_dump(mode="json", by_alias=True, exclude_none=True)


def _room(player: Player) -> dict[str, Any] | None:
    """`Room.Info`; niente se il personaggio non e' in nessuna stanza."""
    return None if player.actor.room.is_void else player.room_payload()


def _clock(player: Player) -> dict[str, Any]:
    """`World.Clock`: l'ora di gioco con il nome del mese nella lingua del giocatore."""
    now = player.server.game_time()
    return _dump(payloads.world_clock(now, player.t(f"weather.months.{now.month}")))


def _sky(player: Player) -> dict[str, Any]:
    """`World.Sky`: il cielo (uguale per tutti: il meteo e' del mondo)."""
    return {"sky": payloads.SKIES[int(player.server.weather.sky)]}


STATE_PACKAGES: dict[str, Callable[[Player], Any]] = {
    "Char.Name": lambda p: _dump(payloads.char_name(p.character)),
    "Char.Info": lambda p: _dump(payloads.char_info(p.character)),
    "Char.Vitals": lambda p: p.vitals_payload(),
    "Char.Status": lambda p: p.status_payload(),
    "Char.Attributes": lambda p: _dump(payloads.char_attributes(p.character)),
    "Char.Resistances": lambda p: _dump(payloads.char_resistances(p.character)),
    "Room.Info": _room,
    "World.Clock": _clock,
    "World.Sky": _sky,
    "Comm.Channel.List": comm.channel_list,
    "Group.List": group.group_list,
    "Combat.Status": combat.combat_status,
    "Combat.Share": combat.combat_share,
}
"""Nome del pacchetto -> funzione. `Char.Name`, `Char.Info`, `Char.Vitals`, `Char.Status`, `Room.Info` sono `auto` (`supports.AUTO_PACKAGES`)."""
