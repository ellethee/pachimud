"""Routing GMCP: i pacchetti `Core.Supports.*` portano un array di stringhe."""

import asyncio
from types import SimpleNamespace

import pytest

from pachimud.character.character import Character
from pachimud.server.gmcp import gmcp_router


def _dispatch(player: SimpleNamespace, package: str, data) -> bool:
    return asyncio.run(gmcp_router.dispatch(package, data, player))


def test_core_supports_set_add_remove() -> None:
    p = SimpleNamespace(gmcp_supports=set())
    assert _dispatch(p, "Core.Supports.Set", ["Char 1", "Room.Info 1"])
    assert p.gmcp_supports == {"char", "room.info"}
    assert _dispatch(p, "core.supports.add", ["Comm.Channel 1"])
    assert _dispatch(p, "Core.Supports.Remove", ["Char"])
    assert p.gmcp_supports == {"room.info", "comm.channel"}


def test_invalid_or_unknown_payload() -> None:
    p = SimpleNamespace(gmcp_supports=set())
    assert not _dispatch(p, "Core.Supports.Set", "Char 1")  # una stringa, non un array
    assert not _dispatch(p, "Core.Supports.Set", {"options": []})  # un oggetto, non un array
    assert not _dispatch(p, "Pacchetto.Inesistente", [])
    assert p.gmcp_supports == set()


def test_package_supported() -> None:
    from pachimud.server.gmcp.supports import package_supported

    assert package_supported("Core.Ping", set())  # Core.* passa sempre
    assert package_supported("Char.Vitals", {"char"}) and package_supported("Room.Info", {"room.info"})
    assert not package_supported("Room.Info", {"char"}) and not package_supported("Char.Vitals", set())
    assert not package_supported("Characters.List", {"char"})  # "char" non e' un prefisso di parola


def test_core_hello_stores_client() -> None:
    p = SimpleNamespace(gmcp_client=None)
    assert _dispatch(p, "Core.Hello", {"Client": "Mudlet", "Version": "4.17"})
    assert p.gmcp_client == "Mudlet 4.17"


def test_outgoing_payloads(make_object) -> None:
    from pachimud.character.character import Character
    from pachimud.server.gmcp.payloads import char_status, char_vitals, room_info
    from pachimud.zone.room.enums import SectorType
    from pachimud.zone.room.room import Exit, Room
    from pachimud.zone.room.enums import Direction
    from pachimud.zone.zone import Zone

    room = Room(
        vnum=400001, name="Piazza", sector_type=SectorType.CITY, zone=Zone(name="Ravnfjord"),
        exits={Direction.NORTH: Exit(target_vnum=400002), Direction.UP: Exit(target_vnum=None)},
    )
    assert room_info(room).model_dump() == {
        "vnum": 400001, "name": "Piazza", "zone": "Ravnfjord", "terrain": "city", "exits": {"n": 400002},
    }
    c = Character(name="Luca", level=3, gold=7, experience=50, hit_points_current=9, hit_points_max=20, mana_current=4, mana_max=8)
    assert char_vitals(c).model_dump(exclude_none=True) == {"hp": 9, "maxhp": 20, "mp": 4, "maxmp": 8, "mvs": 0, "maxmvs": 0}
    assert char_status(c).model_dump() == {"name": "Luca", "level": 3, "gold": 7, "xp": 50, "next_xp": 0}


# --- GMCP del client grafico in italiano ------------------------------------------------------------------------------------


class _Writer:
    """Un writer che ricorda i pacchetti GMCP inviati."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, object]] = []

    def send_gmcp(self, package: str, data: object) -> None:
        self.sent.append((package, data))


def _player():
    """Un Player senza connessione, con un personaggio in una stanza e il writer di prova."""
    from pachimud.character.character import Character
    from pachimud.server.player import Player
    from pachimud.zone.room.enums import SectorType
    from pachimud.zone.room.room import Room
    from pachimud.zone.zone import Zone

    room = Room(vnum=1, name="Piazza", sector_type=SectorType.CITY, zone=Zone(name="Z", vnum=7))
    player = Player.__new__(Player)
    player.gmcp_supports, player.gmcp_sent, player.gmcp_eq, player.gmcp_affects, player.gmcp_warned, player.gmcp_damage = set(), {}, {}, {}, set(), {}
    player.writer = _Writer()  # type: ignore[assignment]
    player.puppet = None
    player.reader = SimpleNamespace(feed_eof=lambda: None)  # type: ignore[assignment]
    player.server = SimpleNamespace(  # type: ignore[assignment]
        game_time=lambda: SimpleNamespace(hours=14, day=15, month=16, year=1233), weather=SimpleNamespace(sky=2), room=lambda vnum: room, pcs={},
    )
    character = Character(name="Luca", level=13, gold=1500, experience=164448, hit_points_current=9, hit_points_max=20, mana_current=4, mana_max=8)
    character.srv = player.server  # type: ignore[assignment]
    character.player = player
    character.room = room
    player.character = character
    return player, character, room


def test_italian_detection() -> None:
    p = SimpleNamespace(gmcp_supports=set(), gmcp_client=None, gmcp_italian=False)
    assert _dispatch(p, "Core.Supports.Set", ["Char 1", "Room.Info 1"])
    assert not p.gmcp_italian  # i client normali non lo accendono
    assert _dispatch(p, "Core.Supports.Add", ["Char.Affects 1"])
    assert p.gmcp_italian
    q = SimpleNamespace(gmcp_supports=set(), gmcp_client=None, gmcp_italian=False)
    assert _dispatch(q, "Core.Hello", {"Client": "ClientProva", "Version": "1"}) and not q.gmcp_italian


def test_italian_bands_and_formats() -> None:
    from pachimud.character.enums import Sex
    from pachimud.server.gmcp import italian as c

    _, ch, _ = _player()
    assert c.thousands(164448) == "164.448" and c.thousands(0) == "0"
    ch.alignment = -600
    assert c.alignment_text(ch) == "Cattivissim" + ("a" if ch.sex == Sex.FEMALE else "o")
    ch.sex = Sex.FEMALE
    assert c.alignment_text(ch) == "Cattivissima"
    ch.alignment = 1000
    assert c.alignment_text(ch) == "Cosi' buona da star male"
    ch.alignment = 0
    assert c.alignment_text(ch) == "Ti senti bilanciata"
    assert c.bonus_text(-1) == "scarso" and c.bonus_text(0) == "normale" and c.bonus_text(2) == "non male" and c.bonus_text(99) == "incredibilmente buono"
    assert c.plain_name("Protezione dall'Acido") == "protezione dall acido"
    assert c.hour_word(14) == "pomeriggio" and c.hour_word(2) == "notte"
    ch.hit_points_current, ch.hit_points_max = 50, 100
    assert c.condition_text(ch) == "tagliato"


def test_il_blocco_compare_fra_le_immunita(monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.server.gmcp import italian as c

    _, ch, _ = _player()
    assert not any(e["nome"] == "BLOCCO" for e in c.char_sri(ch))
    monkeypatch.setattr(c, "holds_immune", lambda who: True)
    assert {"nome": "BLOCCO", "tipo": "immunita'"} in c.char_sri(ch)


def test_italian_state_packets_are_merged_and_sent_once() -> None:
    from pachimud.server.gmcp import italian as c

    player, ch, _ = _player()
    player.gmcp_italian = True
    status = player.status_payload()
    assert status["name"] == "Luca"  # i campi di PachiMud restano
    assert status["monete"] == "1.500" and status["esperienza"] == "164.448" and status["livello_max"] == 13
    assert status["r_danno"] == "nessuna" and status["lingua_attiva"] == "comune" and status["posta"] == 0
    vit = player.vitals_payload()
    assert vit["hp"] == vit["pf"] == 9 and vit["mn_max"] == 8  # `an`/`an_max` sono dell'estensione necromancer (testati in test_extra_necromancer)
    c.sync(player)
    sent: list = player.writer.sent  # type: ignore[attr-defined]
    names = [n for n, _ in sent]
    for expected in ("Char.Base", "Char.Vitals", "Char.Status", "Room.Info", "World.Time", "World.Weather", "Char.Sri", "Char.Inv", "Char.Groups"):
        assert expected in names
    data = dict(sent)
    assert data["Room.Info"]["znum"] == 7 and data["World.Time"] == {"ora": "pomeriggio", "giorno": 16, "mese": 17, "anno": 1233}
    assert data["World.Weather"] == {"meteo": 2}
    sent.clear()
    c.sync(player)
    assert sent == []  # niente e' cambiato
    ch.hit_points_current = 10
    c.sync(player)
    assert [n for n, _ in sent] == ["Char.Vitals"]


def test_non_italian_client_gets_no_italian_packets() -> None:
    player, _, _ = _player()
    player.gmcp_supports = {"char"}
    player.send_char_vitals()
    assert player.writer.sent == [("Char.Vitals", {"hp": 9, "maxhp": 20, "mp": 4, "maxmp": 8, "mvs": 0, "maxmvs": 0})]  # type: ignore[attr-defined]


def test_italian_affects_warning() -> None:
    from pachimud.server.gmcp import italian as c

    player, ch, _ = _player()
    player.gmcp_italian = True
    c.sync(player)
    sent: list = player.writer.sent  # type: ignore[attr-defined]
    sent.clear()
    ch.affects["SANCTUARY"] = 5
    c.sync(player)
    ch.affects["SANCTUARY"] = 1
    c.sync(player)
    c.sync(player)  # il pre-avviso e' uno solo
    del ch.affects["SANCTUARY"]
    c.sync(player)
    assert [d["azione"] for n, d in sent if n == "Char.Affects"] == [1, 2, 3]  # type: ignore[index]


def test_italian_groups_and_dpm() -> None:
    from pachimud.mob.mob import Mob
    from pachimud.server.gmcp import italian as c

    player, ch, room = _player()
    assert c.char_groups(ch) == []
    foe = Mob(name="orco", hit_points_current=30, hit_points_max=100)
    foe.srv = ch.srv
    foe.room = room
    ch.fighting, foe.fighting = foe, ch
    rows = c.char_groups(ch)
    assert [(r["nome"], r["ruolo"]) for r in rows] == [("Luca", 0), ("orco", 2)] and rows[1]["stato"] == "ferito"
    player.gmcp_italian = True
    c.record_damage(ch, 12)
    assert c.char_dpm(ch) == [{"nome": "Luca", "percentuale": 100}]
