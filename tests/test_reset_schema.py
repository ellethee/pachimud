"""Schema dei reset: gli oggetti nell'inventario di un mob e nei contenitori non hanno una stanza."""

from pathlib import Path

from pachimud.config.loader import load_yaml
from pachimud.zone.schema.loader_zone import LoaderResetFile
from pachimud.zone.zone import ZoneResetObject, ZoneResetObjectInventory


def test_ravnfjord_resets_load() -> None:
    f = load_yaml(Path("definitions/zones/RavnFjord/resets.yaml"), LoaderResetFile)
    inv = f.resets.mobs[0].inventory[0]
    assert (inv.obj_vnum, inv.wear_slot) == (400000, "WIELD")
    assert f.resets.objects[0].room_vnum == 400000


def test_inventory_and_container_content_have_no_room() -> None:
    f = LoaderResetFile.model_validate({"resets": {"mobs": [{
        "mob_vnum": 1, "max_existing": 1, "room_vnum": 2, "room_limit": 1,
        "inventory": [{"obj_vnum": 3, "max_existing": 1, "contains": [{"obj_vnum": 4, "max_existing": 1}]}],
    }]}})
    item = f.resets.mobs[0].inventory[0]
    assert item.wear_slot is None and item.contains[0].obj_vnum == 4


def test_runtime_dataclasses() -> None:
    assert ZoneResetObjectInventory(obj_vnum=1, max_existing=1).wear_slot is None
    assert ZoneResetObject(obj_vnum=1, max_existing=1, room_vnum=2, room_limit=1).contains == []


def test_door_resets_apply_to_exits(tmp_path, cfg_path) -> None:
    """`direction` del reset e' una stringa ("NORTH"): deve combaciare con le uscite (`Direction`)."""
    from pachimud.server.pachimud_server import PachimudServer
    from pachimud.zone.room.enums import Direction

    srv = PachimudServer(cfg_path)
    srv.zone_manager.load_zone_by_room(400001)
    srv.zone_manager.reset_zone(next(z for z in srv.zone_manager.zones.values() if 400001 in z.rooms))
    exit_ = srv.zone_manager.rooms[400001].exits[Direction.NORTH]
    assert exit_.is_open and not exit_.is_locked


def test_reset_adds_what_is_missing_and_keeps_player_objects(cfg_path) -> None:
    """Il reset non toglie nulla (stanza donazioni compresa), ricrea mob mancanti e rispetta i limiti."""
    from pachimud.server.pachimud_server import PachimudServer
    from pachimud.zone.enums import ZoneResetMode

    srv = PachimudServer(cfg_path)
    zm = srv.zone_manager
    zm.load_zone_by_room(400045)
    zone = next(z for z in zm.zones.values() if 400045 in z.rooms)
    donation, before = zm.rooms[400045], len(zm.rooms[400045].objects_present)
    dropped = srv.object_manager.get_new_instance(400010)
    donation.objects_present.append(dropped)
    mob = next(iter(zone.mobs.values()))
    srv.mob_manager.mobs.pop(mob.instance_id)  # un mob morto
    zm.rooms[mob.current_room_vnum].characters_present.remove(mob)
    zm.reset_zone(zone)
    assert dropped in donation.objects_present and len(donation.objects_present) >= before + 1
    assert any(m.vnum == mob.vnum for m in srv.mob_manager.mobs.values())  # ricreato
    count = len(srv.mob_manager.mobs)
    zm.reset_zone(zone)
    assert len(srv.mob_manager.mobs) == count  # al limite: niente doppioni

    object.__setattr__(zone, "lifespan_minutes", 2)
    object.__setattr__(zone, "reset_mode", ZoneResetMode.ALWAYS)
    zm.ages.clear()
    zm.update_zones()
    zm.update_zones()
    assert zm.ages[zone.vnum] == 2
    zm.update_zones()  # scaduta: si resetta e riparte da 0
    assert zm.ages[zone.vnum] == 0


def test_reset_fills_containers_with_contains(monkeypatch, cfg_path) -> None:
    """`contains` di un oggetto a terra e dell'inventario di un mob: gli oggetti dentro il contenitore (`contains`)."""
    from pachimud.server.pachimud_server import PachimudServer
    from pachimud.zone.zone import ZoneResetContent, ZoneResetObject

    srv = PachimudServer(cfg_path)
    zm = srv.zone_manager
    zm.load_zone_by_room(400045)
    zone = next(z for z in zm.zones.values() if 400045 in z.rooms)
    room = zm.rooms[400045]
    chest = ZoneResetObject(
        obj_vnum=400036, max_existing=None, room_vnum=400045, room_limit=0,
        contains=[ZoneResetContent(obj_vnum=400010, max_existing=None)],
    )
    zone.resets.objects.append(chest)
    monkeypatch.setattr(type(zm), "load_zone_resets", lambda self, z: None)  # tiene il reset di prova
    zm.reset_zone(zone)
    box = [o for o in room.objects_present if o.vnum == 400036 and o.contents]
    assert box and [o.vnum for o in box[0].contents] == [400010]
