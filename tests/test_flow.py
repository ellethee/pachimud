"""Corrente d'acqua e stanze teletrasporto (`zone/flow.py`)."""

from types import SimpleNamespace as NS

import pytest
from pydantic import ValidationError

from pachimud.character.creature import Creature
from pachimud.zone.flow import flow_tick
from pachimud.zone.room.enums import SectorType
from pachimud.zone.room.room import Room
from pachimud.zone.room.schema.loader_room import RoomProto


def _world(a: dict, b: dict):
    """Due stanze collegate verso nord (a -> b) con un server finto che le conosce."""
    rooms = {1: Room.load_from_proto(RoomProto.model_validate({"vnum": 1, "name": "a", "description": "d", "exits": {"NORTH": {"target_vnum": 2}}, **a})),
             2: Room.load_from_proto(RoomProto.model_validate({"vnum": 2, "name": "b", "description": "d", **b}))}
    mgr = NS(rooms=rooms, get=lambda v: rooms[v], cfg=None)
    from pachimud.zone.room.room import VOID_ROOM
    srv = NS(room=lambda v: rooms.get(v, VOID_ROOM), zone_manager=mgr)
    for r in rooms.values():
        r.manager = mgr  # type: ignore[assignment]
    return srv, rooms


def _put(srv, room: Room, name: str = "Bo", **kw) -> Creature:
    said: list[str] = []
    c = Creature(name=name, **kw)
    c.srv, c.player = srv, NS(t=lambda key, **p: key, send_message=said.append, show_room=lambda moved=False: said.append("show"))  # type: ignore[assignment]
    c.said = said  # type: ignore[attr-defined]
    room.enter(c)
    return c


def test_la_corrente_trascina_personaggi_e_oggetti_ma_non_chi_vola(make_object) -> None:
    srv, rooms = _world({"sector_type": "WATER_NOSWIM", "current": {"speed": 3, "direction": "north"}}, {"sector_type": "WATER_NOSWIM"})
    swimmer, flyer = _put(srv, rooms[1], "A"), _put(srv, rooms[1], "B")
    flyer.affects["FLYING"] = 5
    rooms[1].objects_present.append(make_object())
    for _ in range(2):
        flow_tick(srv)
    assert swimmer.room is rooms[1] and rooms[1].objects_present  # non ancora: la spinta e' al terzo pulse
    flow_tick(srv)
    assert swimmer.room is rooms[2] and flyer.room is rooms[1]
    assert rooms[2].objects_present and not rooms[1].objects_present
    rooms[1].sector_type = SectorType.UNDERWATER  # sott'acqua trascina anche chi vola
    for _ in range(3):
        flow_tick(srv)
    assert flyer.room is rooms[2]


def test_la_corrente_vale_solo_in_acqua() -> None:
    with pytest.raises(ValidationError):
        RoomProto.model_validate({"vnum": 1, "name": "a", "description": "d", "sector_type": "FIELD", "current": {"speed": 15, "direction": "NORTH"}})


def test_il_teletrasporto_porta_via_dopo_il_tempo_e_rispetta_no_mob(make_object) -> None:
    srv, rooms = _world({"teleport": {"time": 2, "room": 2, "no_mob": True, "countdown": 1}}, {})
    pc, mob = _put(srv, rooms[1], "A"), _put(srv, rooms[1], "M", is_mob=True)
    rooms[1].objects_present.append(make_object())
    flow_tick(srv)
    assert pc.room is rooms[1]
    flow_tick(srv)
    assert pc.room is rooms[2] and mob.room is rooms[1] and rooms[2].objects_present
    assert "show" not in pc.said  # type: ignore[attr-defined]  # senza `look` la stanza d'arrivo non si mostra
    rooms[1].teleport.no_objects = True  # type: ignore[union-attr]
    rooms[1].objects_present.append(make_object())
    flow_tick(srv)
    flow_tick(srv)
    assert rooms[1].objects_present  # `no_objects`


def test_il_teletrasporto_casuale_dura_al_massimo_time(monkeypatch: pytest.MonkeyPatch) -> None:
    srv, rooms = _world({"teleport": {"time": 50, "room": 2, "random_time": True}}, {})
    monkeypatch.setattr("pachimud.zone.flow.randint", lambda lo, hi: 1)
    pc = _put(srv, rooms[1])
    flow_tick(srv)
    assert pc.room is rooms[2]
