"""Uscite verso una zona non ancora caricata (le zone si caricano alla prima richiesta di una loro stanza)."""

from typing import Any

import pytest

from fakes import NS
from pachimud.character.character import Character
from pachimud.command.movement import move
from pachimud.config.schema.pachimud import PachimudConfig
from pachimud.zone.manager import ZoneManager
from pachimud.zone.room.enums import Direction
from pachimud.zone.room.room import Exit, Room
from pachimud.zone.zone import Zone


@pytest.fixture
def square(monkeypatch: pytest.MonkeyPatch) -> Room:
    """Una piazza caricata, con un'uscita a est verso la locanda: stanza di un'altra zona (`max_level` 10), ancora da caricare."""
    manager = ZoneManager(srv=NS(cfg=PachimudConfig(start_room=1)))
    manager.zones = {1: Zone(vnum=1, bottom_vnum=1, top_vnum=99), 2: Zone(vnum=2, bottom_vnum=100, top_vnum=199, max_level=10)}

    def load_zone(self: ZoneManager, zone: Zone) -> Zone:
        """Solo la stanza, senza YAML ne' reset."""
        self.rooms[100] = zone.rooms[100] = Room(vnum=100, name="Locanda", zone=zone, manager=self)
        return zone

    monkeypatch.setattr(ZoneManager, "load_zone", load_zone)
    room = Room(vnum=1, name="Piazza", zone=manager.zones[1], manager=manager)
    room.exits[Direction.EAST] = Exit(direction=Direction.EAST, target_vnum=100, room=room, is_open=True)
    manager.rooms[1] = room
    return room


def _player(room: Room, monkeypatch: pytest.MonkeyPatch, said: list[str]) -> Character:
    """Un giocatore di livello 20 in `room`; i messaggi che riceve finiscono in `said`, come chiavi."""

    def message(self: Character, text: str, *args: Any, **kwargs: Any) -> None:
        said.append(text)

    monkeypatch.setattr(Character, "message", message)
    monkeypatch.setattr(Character, "t", lambda self, key, **kwargs: key)
    ch = Character(name="Anna", level=20)
    ch.srv, ch.current_room_vnum = NS(room=room.manager.get), room.vnum
    room.characters_present.append(ch)
    return ch


def test_a_player_sees_the_exit_to_a_zone_not_loaded_yet(square: Room, monkeypatch: pytest.MonkeyPatch) -> None:
    ch = _player(square, monkeypatch, [])
    assert "Locanda" in square.show_exits(ch)


def test_the_zone_max_level_holds_for_the_first_player_in(square: Room, monkeypatch: pytest.MonkeyPatch) -> None:
    said: list[str] = []
    ch = _player(square, monkeypatch, said)
    move(ch, "east")
    assert said == ["commands.movement.move.errors.zone_level"]
    assert ch.current_room_vnum == 1


def test_without_players_the_neighbouring_zone_stays_unloaded(square: Room) -> None:
    """Un mob che guarda le sue uscite non carica la zona accanto, o il mondo si caricherebbe a catena."""
    square.characters_present.append(NS(is_mob=True))
    assert square.exits[Direction.EAST].target_room is None
    assert 100 not in square.manager.rooms
