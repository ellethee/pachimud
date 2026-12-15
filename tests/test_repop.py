"""Repop a percentuale (`repop_percent`) di mob e oggetti nei reset."""

from pathlib import Path

import pytest

from pachimud.zone.schema.loader_zone import LoaderResetFile


def test_repop_roll_usa_la_percentuale_della_copia_e_l_ultima_per_le_successive(monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.zone import manager

    assert manager.repop_roll([], 5)  # nessuna percentuale: sempre
    monkeypatch.setattr(manager, "random", lambda: 0.5)  # 50
    assert manager.repop_roll([90], 0) and not manager.repop_roll([10], 0)
    assert manager.repop_roll([90, 10], 0) and not manager.repop_roll([90, 10], 1)
    assert not manager.repop_roll([90, 10], 7)  # l'ultimo valore vale per tutte le copie dopo
    f = LoaderResetFile.model_validate({"resets": {"objects": [{"obj_vnum": 1, "room_vnum": 2, "room_limit": 1, "repop_percent": [90, 0.1]}]}})
    assert f.resets.objects[0].repop_percent == [90, 0.1]


def test_repop_a_percentuale_di_un_mob_e_di_un_oggetto(monkeypatch: pytest.MonkeyPatch, cfg_path) -> None:
    """`[100, 0]`: la prima copia si carica sempre, la seconda mai (anche se `max_existing` ne ammetterebbe di piu')."""
    from pachimud.server.pachimud_server import PachimudServer
    from pachimud.zone.zone import ZoneResetMob, ZoneResetObject

    srv = PachimudServer(cfg_path)
    zm = srv.zone_manager
    zm.load_zone_by_room(400045)
    zone = next(z for z in zm.zones.values() if 400045 in z.rooms)
    room, mob_vnum = zm.rooms[400045], next(iter(zone.mobs.values())).vnum
    zone.resets.mobs[:] = [ZoneResetMob(mob_vnum=mob_vnum, max_existing=5, room_vnum=400045, room_limit=0, repop_percent=[100, 0])]
    zone.resets.objects[:] = [ZoneResetObject(obj_vnum=400010, max_existing=5, room_vnum=400045, room_limit=0, repop_percent=[100, 0])]
    for m in list(srv.mob_manager.mobs.values()):
        srv.mob_manager.mobs.pop(m.instance_id)
        if m.room is not None:
            m.room.characters_present.remove(m)
    room.objects_present[:] = []
    monkeypatch.setattr(type(zm), "load_zone_resets", lambda self, z: None)
    for _ in range(3):
        zm.reset_zone(zone)
    assert len([m for m in srv.mob_manager.mobs.values() if m.vnum == mob_vnum]) == 1
    assert len([o for o in room.objects_present if o.vnum == 400010]) == 1


def test_a_reset_with_an_unknown_object_does_not_stop_the_zone() -> None:
    """Un vnum d'oggetto che non esiste (zona modificata a mano) non deve fermare il reset: si salta, il resto si riempie."""
    from types import SimpleNamespace as NS

    from pachimud.object.manager import ObjectManager
    from pachimud.zone.manager import ZoneManager
    from pachimud.zone.zone import ZoneResetContent

    srv = NS()
    objects = ObjectManager(srv=srv)  # type: ignore[arg-type]
    srv.object_manager = objects
    manager = ZoneManager(srv=srv)  # type: ignore[arg-type]
    container = NS(contents=[], vnum=1)
    manager._fill(NS(objects={}), container, [ZoneResetContent(obj_vnum=999)], {})  # type: ignore[arg-type]
    assert container.contents == []
