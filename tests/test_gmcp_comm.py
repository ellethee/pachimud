"""`Comm.Channel.Enable`, `Comm.Channel.Disable` e `Comm.Channel.Players` (standard IRE) e il campo `enabled` di `Comm.Channel.List`."""

import asyncio
from typing import Any

from fakes import NS as SimpleNamespace
from gmcp_helpers import make_player

from pachimud.character.character import Character
from pachimud.server.gmcp import comm, gmcp_router


def _prepared() -> tuple[Any, Any, Any, list]:
    """`(player, personaggio, stanza, messaggi inviati)`; il personaggio ricorda le righe che riceve in `heard`."""
    player, ch, room = make_player()
    player.language = None
    player.server.i18n = SimpleNamespace(t=lambda key, lang, **a: f"<{key}>")
    ch.heard = []
    ch.message = ch.heard.append
    return player, ch, room, player.writer.sent


def _names(rows: list[dict[str, Any]]) -> dict[str, bool]:
    """Il canale -> se e' acceso."""
    return {r["name"]: r["enabled"] for r in rows}


def test_la_lista_dice_quali_canali_sono_spenti() -> None:
    player, ch, _, _ = _prepared()
    assert all(_names(comm.channel_list(player)).values())
    ch.preferences = ["nogossip", "notell", "deaf"]
    assert _names(comm.channel_list(player)) == {"say": True, "tell": False, "shout": False, "gossip": False, "auction": True}


def test_enable_riaccende_il_canale_e_rimanda_la_lista() -> None:
    player, ch, _, sent = _prepared()
    ch.preferences = ["nogossip", "noshout"]
    assert asyncio.run(gmcp_router.dispatch("Comm.Channel.Enable", "Gossip", player))
    assert ch.preferences == ["noshout"]  # solo il suo interruttore
    assert ch.heard == ["<commands.channels.nogossip.player.hear>"]
    assert sent[-1][0] == "Comm.Channel.List" and _names(sent[-1][1])["gossip"] is True
    assert player.gmcp_sent["Comm.Channel.List"] == sent[-1][1]  # il giro periodico non lo rimanda


def test_enable_di_un_canale_gia_acceso_o_che_non_si_spegne_non_fa_nulla() -> None:
    player, ch, _, sent = _prepared()
    ch.preferences = ["notell"]
    for name in ("gossip", "say", "commune", "inesistente"):
        assert asyncio.run(gmcp_router.dispatch("Comm.Channel.Enable", name, player))
    assert ch.preferences == ["notell"] and sent == [] and ch.heard == []


def test_disable_spegne_il_canale_e_rimanda_la_lista() -> None:
    player, ch, _, sent = _prepared()
    ch.preferences = ["noshout"]
    assert asyncio.run(gmcp_router.dispatch("Comm.Channel.Disable", "Gossip", player))
    assert ch.preferences == ["noshout", "nogossip"]
    assert ch.heard == ["<commands.channels.nogossip.player.mute>"]
    assert sent[-1][0] == "Comm.Channel.List" and _names(sent[-1][1])["gossip"] is False
    sent.clear()
    for name in ("gossip", "say", "commune"):  # gia' spento, o un canale che non si spegne: nessun effetto
        assert asyncio.run(gmcp_router.dispatch("Comm.Channel.Disable", name, player))
    assert ch.preferences == ["noshout", "nogossip"] and sent == []


def test_players_elenca_i_collegati_con_i_loro_canali() -> None:
    player, ch, room, sent = _prepared()
    bo, ghost = Character(name="Bo"), Character(name="Ombra")
    bo.srv = ghost.srv = player.server  # la stanza si ricava dal server
    bo.room, bo.preferences = room, ["noauction"]
    ghost.room, ghost.invis_level = room, 99
    player.server.pcs = {"luca": player, "bo": SimpleNamespace(character=bo), "ombra": SimpleNamespace(character=ghost), "login": SimpleNamespace(character=None)}
    assert asyncio.run(gmcp_router.dispatch("Comm.Channel.Players", None, player))
    assert sent == [("Comm.Channel.Players", [
        {"name": "Luca", "channels": ["say", "tell", "shout", "gossip", "auction"]},
        {"name": "Bo", "channels": ["say", "tell", "shout", "gossip"]},
    ])]
