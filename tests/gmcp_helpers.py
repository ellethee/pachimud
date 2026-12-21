"""Un `Player` senza connessione, per provare i pacchetti GMCP."""

from typing import Any

from fakes import NS as SimpleNamespace


class Writer:
    """Un writer che ricorda i pacchetti GMCP inviati."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, object]] = []

    def send_gmcp(self, package: str, data: object) -> None:
        self.sent.append((package, data))


def make_player() -> tuple[Any, Any, Any]:
    """Un Player senza connessione, con un personaggio in una stanza e il writer di prova."""
    from pachimud.character.character import Character
    from pachimud.server.player import Player
    from pachimud.zone.room.enums import SectorType
    from pachimud.zone.room.room import Room
    from pachimud.zone.zone import Zone

    room = Room(vnum=1, name="Piazza", sector_type=SectorType.CITY, zone=Zone(name="Z", vnum=7))
    player = Player.__new__(Player)
    player.gmcp_supports, player.gmcp_sent, player.gmcp_damage = set(), {}, {}
    player.writer = Writer()  # type: ignore[assignment]
    player.puppet = None
    player.reader = SimpleNamespace(feed_eof=lambda: None)
    player.server = SimpleNamespace(pcs={}, room=lambda vnum: room)
    character = Character(name="Luca", level=13, gold=1500, experience=164448, hit_points_current=9, hit_points_max=20, mana_current=4, mana_max=8)
    character.srv = player.server
    character.player = player
    character.room = room
    player.character = character
    return player, character, room
