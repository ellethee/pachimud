"""GMCP della stanza (`Room.Players`, mostri in `Char.Items`), del gruppo (`Group.List`) e del combattimento (`Combat.Status`, `Combat.Share`)."""

from typing import Any

from fakes import NS as SimpleNamespace
from gmcp_helpers import make_player

from pachimud.character.character import Character
from pachimud.mob.mob import Mob
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import ContainerProto
from pachimud.server.gmcp import combat, gmcp_router
from pachimud.zone.room.enums import SectorType
from pachimud.zone.room.room import Room
from pachimud.server.gmcp.ids import thing_id
from pachimud.server.gmcp.sync import sync


def _prepared() -> tuple[Any, Any, Any, list]:
    """`(player, personaggio, stanza, messaggi inviati)`."""
    player, ch, room = make_player()
    player.language = None
    player.server.i18n = SimpleNamespace(t=lambda key, lang, **a: f"<{key}>")
    return player, ch, room, player.writer.sent


def _other(player: Any, room: Any, name: str = "Bo", **kw: Any) -> Character:
    """Un altro personaggio nella stanza `room`."""
    other = Character(name=name, level=5, hit_points_current=10, hit_points_max=10, **kw)
    other.srv = SimpleNamespace(room=lambda vnum: room)
    other.room = room
    return other


def _orc(player: Any, room: Any, **kw: Any) -> Mob:
    """Un mostro nella stanza `room`."""
    mob = Mob(srv=SimpleNamespace(room=lambda vnum: room), is_mob=True, name="Orco", short_description="un orco", keywords="orco", hit_points_current=20,
              hit_points_max=20, **kw)
    mob.room = room
    return mob


def test_ogni_cosa_ha_il_suo_numero_che_non_cambia() -> None:
    a, b = SimpleNamespace(), SimpleNamespace()
    assert thing_id(a) == thing_id(a) != thing_id(b)


def test_room_players_lista_poi_chi_arriva_e_chi_parte() -> None:
    player, ch, room, sent = _prepared()
    _other(player, room, "Bo")
    _orc(player, room)  # i mostri non sono giocatori
    sync(player)
    assert sent == []
    player.gmcp_supports = {"room.players"}
    sync(player)
    assert sent == [("Room.Players", [{"name": "Bo", "fullname": "Bo"}])]
    sent.clear()
    sync(player)
    assert sent == []
    amy = _other(player, room, "Amy")
    sync(player)
    assert sent == [("Room.AddPlayer", {"name": "Amy", "fullname": "Amy"})]
    sent.clear()
    amy.title = "la Saggia"
    sync(player)
    assert sent == [("Room.RemovePlayer", "Amy"), ("Room.AddPlayer", {"name": "Amy", "fullname": "Amy la Saggia"})]
    sent.clear()
    room.characters_present.remove(amy)
    sync(player)
    assert sent == [("Room.RemovePlayer", "Amy")]


def test_i_mostri_e_i_cadaveri_stanno_in_char_items_room() -> None:
    player, ch, room, sent = _prepared()
    orc = _orc(player, room, flags=["aggressive"])
    corpse = Object(ContainerProto(object_type="CONTAINER", vnum=9, keywords="cadavere", short_description="il cadavere di un orco",
                                   long_description="l", wear_flags=["TAKE"], corpse=True))
    room.objects_present.append(corpse)
    player.gmcp_supports = {"char.items"}
    sync(player)
    room_list = next(d for n, d in sent if n == "Char.Items.List" and d["location"] == "room")
    by_id = {i["id"]: i for i in room_list["items"]}
    assert by_id[thing_id(orc)] == {"id": thing_id(orc), "name": "un orco", "attrib": "m", "vnum": 0, "fighting": False, "flags": ["aggressive"]}
    assert "d" in by_id[thing_id(corpse)]["attrib"]
    sent.clear()
    orc.fighting = ch
    sync(player)
    assert [(n, d["item"]["fighting"]) for n, d in sent] == [("Char.Items.Update", True)]


def test_il_gruppo_ha_il_capo_e_i_membri_anche_lontani() -> None:
    player, ch, room, sent = _prepared()
    player.gmcp_supports = {"group.list"}
    sync(player)
    assert sent == [("Group.List", {"members": []})]  # in nessun gruppo
    sent.clear()
    bo = _other(player, room, "Bo", class_id="warrior")
    elsewhere = Room(vnum=2, name="Altrove", sector_type=SectorType.CITY, zone=room.zone)
    far = _other(player, elsewhere, "Cy")
    for m in (bo, far):
        m.following, m.grouped = ch, True
        ch.followers.append(m)
    ch.grouped = True
    sync(player)
    [(name, data)] = sent
    assert name == "Group.List" and data["leader"] == "Luca"
    rows = {m["name"]: m for m in data["members"]}
    assert list(rows) == ["Luca", "Bo", "Cy"]
    assert rows["Luca"]["leader"] and not rows["Bo"]["leader"] and rows["Bo"]["here"] and not rows["Cy"]["here"]
    assert rows["Bo"] == {"id": thing_id(bo), "name": "Bo", "class": "warrior", "level": 5, "hp": 10, "maxhp": 10, "mp": 0, "maxmp": 0,
                          "ep": bo.move_current, "maxep": bo.move_max, "here": True, "leader": False}
    sent.clear()
    bo.hit_points_current = 4
    sync(player)
    assert [n for n, _ in sent] == ["Group.List"] and sent[0][1]["members"][1]["hp"] == 4


def test_combat_status_ha_il_bersaglio_e_chi_combatte_il_gruppo() -> None:
    player, ch, room, sent = _prepared()
    player.gmcp_supports = {"combat.status"}
    sync(player)
    assert sent == [("Combat.Status", {"active": False, "target": None, "enemies": []})]
    sent.clear()
    orc, wolf = _orc(player, room), _orc(player, room)
    wolf.name = "Lupo"
    bo = _other(player, room, "Bo")
    bo.following, bo.grouped, ch.grouped = ch, True, True
    ch.followers.append(bo)
    ch.fighting, orc.fighting, wolf.fighting = orc, ch, bo
    orc.hit_points_current = 5
    sync(player)
    [(_, data)] = sent
    assert data["active"] and data["target"] == {"id": thing_id(orc), "name": "Orco", "health_percent": 25}
    assert data["enemies"] == [{"id": thing_id(orc), "name": "Orco", "health_percent": 25, "target": thing_id(ch)},
                               {"id": thing_id(wolf), "name": "Lupo", "health_percent": 100, "target": thing_id(bo)}]


def test_combat_share_dice_chi_ha_fatto_piu_danno_e_riparte_da_zero() -> None:
    player, ch, room, sent = _prepared()
    player.gmcp_supports = {"combat.share"}
    orc = _orc(player, room)
    ch.fighting, orc.fighting = orc, ch
    assert combat.combat_share(player) == {"members": []}
    combat.record_damage(ch, 30)
    combat.record_damage(ch, 10)
    combat.record_damage(ch, 0)  # niente
    combat.record_damage(orc, 99)  # un mostro non ha un giocatore
    assert combat.combat_share(player) == {"members": [{"name": "Luca", "damage": 40, "percent": 100}]}
    sync(player)
    assert sent[-1] == ("Combat.Share", {"members": [{"name": "Luca", "damage": 40, "percent": 100}]})
    ch.fighting = orc.fighting = None  # finito
    sent.clear()
    sync(player)
    assert sent == [("Combat.Share", {"members": []})] and player.gmcp_damage == {}


def test_il_danno_non_si_somma_a_chi_non_ha_un_client_gmcp() -> None:
    player, ch, room, sent = _prepared()
    combat.record_damage(ch, 10)
    assert player.gmcp_damage == {}


def test_la_richiesta_rimanda_i_giocatori_anche_senza_supports() -> None:
    import asyncio

    player, ch, room, sent = _prepared()
    _other(player, room, "Bo")
    assert asyncio.run(gmcp_router.dispatch("Room.Players.Get", None, player))
    assert sent == [("Room.Players", [{"name": "Bo", "fullname": "Bo"}])]
