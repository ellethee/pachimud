"""Routing GMCP: i pacchetti `Core.Supports.*` portano un array di stringhe."""

import asyncio
from typing import Any
from fakes import NS as SimpleNamespace


from pachimud.server.gmcp import gmcp_router


def _dispatch(player: Any, package: str, data) -> bool:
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
        vnum=400001, name="Piazza", sector_type=SectorType.CITY, zone=Zone(name="Ravnfjord"), flags=["INDOORS"],
        exits={Direction.NORTH: Exit(target_vnum=400002), Direction.UP: Exit(target_vnum=None)},
    )
    assert room_info(room).model_dump() == {
        "num": 400001, "name": "Piazza", "area": "Ravnfjord", "environment": "city", "details": ["indoors"],
        "exits": {"n": 400002}, "doors": {},
    }
    c = Character(name="Luca", level=3, gold=7, experience=50, hit_points_current=9, hit_points_max=20, mana_current=4, mana_max=8)
    assert char_vitals(c).model_dump(exclude_none=True) == {"hp": 9, "maxhp": 20, "mp": 4, "maxmp": 8, "ep": 0, "maxep": 0, "nl": 0}
    status = char_status(c).model_dump()
    assert {k: status[k] for k in ("name", "level", "gold", "xp", "next_xp", "position")} == {
        "name": "Luca", "level": 3, "gold": 7, "xp": 50, "next_xp": 0, "position": c.position.name.lower()}
    assert set(status) == {"name", "level", "max_level", "gold", "xp", "next_xp", "position", "alignment", "armor_class", "hitroll",
                           "damroll", "hunger", "thirst", "drunk"}


def test_room_info_porte_e_passaggi_segreti() -> None:
    """Le porte si dicono (aperta, chiusa, a chiave); una porta segreta chiusa non compare, come nel testo della stanza."""
    from pachimud.server.gmcp.payloads import room_info
    from pachimud.zone.room.enums import Direction, DoorFlag, SectorType
    from pachimud.zone.room.room import Exit, Room
    from pachimud.zone.zone import Zone

    def door(target: int, **kw: Any) -> Exit:
        return Exit(target_vnum=target, door_flag=DoorFlag.CLOSABLE, **kw)

    room = Room(vnum=1, name="Sala", sector_type=SectorType.INSIDE, zone=Zone(name="Z"), exits={
        Direction.NORTH: door(2, is_open=True), Direction.EAST: door(3), Direction.SOUTH: door(4, is_locked=True),
        Direction.WEST: door(5, keywords="secret muro"), Direction.DOWN: Exit(target_vnum=6)})
    info = room_info(room).model_dump()
    assert info["exits"] == {"n": 2, "e": 3, "s": 4, "d": 6}  # niente "w": il passaggio segreto chiuso non si vede
    assert info["doors"] == {"n": "open", "e": "closed", "s": "locked"}
    room.exits[Direction.WEST].is_open = True  # aperto, si vede
    assert room_info(room).model_dump()["exits"]["w"] == 5


def test_get_rimanda_lo_stato_anche_senza_supports() -> None:
    sent: list[tuple[str, object]] = []
    p = SimpleNamespace(character=object(), actor=SimpleNamespace(room=SimpleNamespace(is_void=False)), gmcp_supports=set(), gmcp_sent={},
                        vitals_payload=lambda: {"hp": 1}, status_payload=lambda: {"level": 2}, room_payload=lambda: {"num": 3},
                        send_gmcp=lambda package, data, force=False: sent.append((package, data)))
    for package in ("Char.Vitals.Get", "Char.Status.Get", "Room.Info.Get"):
        assert _dispatch(p, package, {})
    assert sent == [("Char.Vitals", {"hp": 1}), ("Char.Status", {"level": 2}), ("Room.Info", {"num": 3})]
    assert p.gmcp_sent == {"Char.Vitals": {"hp": 1}, "Char.Status": {"level": 2}, "Room.Info": {"num": 3}}  # il giro periodico non li rimanda
    sent.clear()
    p.character = None  # prima del login: niente
    assert _dispatch(p, "Char.Status.Get", {}) and sent == []


def test_goodbye_dice_perche_si_chiude() -> None:
    from pachimud.server.player import Player

    sent: list[tuple[str, object]] = []
    p = SimpleNamespace(send_gmcp=lambda package, data=None, force=False: sent.append((package, data)), t=lambda key: f"<{key}>")
    Player.goodbye(p, "quit")  # un giocatore finto: basta `send_gmcp` e `t`
    assert sent == [("Core.Goodbye", "<server.goodbye.quit>")]


def test_ping_si_risponde_e_il_keepalive_si_accetta() -> None:
    sent: list[tuple[str, object]] = []
    p = SimpleNamespace(send_gmcp=lambda package, data=None, force=False: sent.append((package, data)))
    assert _dispatch(p, "Core.Ping", None) and _dispatch(p, "Core.Ping", 42)  # con o senza il numero del ritardo medio
    assert _dispatch(p, "Core.KeepAlive", None)
    assert sent == [("Core.Ping", None), ("Core.Ping", None)]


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
    player.gmcp_supports, player.gmcp_sent = set(), {}
    player.writer = _Writer()  # type: ignore[assignment]
    player.puppet = None
    player.reader = SimpleNamespace(feed_eof=lambda: None)
    player.server = SimpleNamespace(pcs={}, room=lambda vnum: room)
    character = Character(name="Luca", level=13, gold=1500, experience=164448, hit_points_current=9, hit_points_max=20, mana_current=4, mana_max=8)
    character.srv = player.server
    character.player = player
    character.room = room
    player.character = character
    return player, character, room


def test_sync_manda_solo_cio_che_il_client_ha_chiesto_e_solo_se_cambia() -> None:
    from pachimud.server.gmcp.sync import sync

    player, ch, _ = _player()
    sync(player)
    assert player.writer.sent == []  # il client non ha chiesto niente  # type: ignore[attr-defined]
    player.gmcp_supports = {"char"}  # `Char` porta con se' `Char.Vitals` e `Char.Status`, non `Room.Info`
    sync(player)
    sent: list = player.writer.sent  # type: ignore[attr-defined]
    assert [n for n, _ in sent] == ["Char.Name", "Char.Info", "Char.Vitals", "Char.Status"]  # i `auto` di `Char`
    assert dict(sent)["Char.Name"] == {"name": "Luca", "fullname": "Luca"} and dict(sent)["Char.Info"]["sex"] == "neutral"
    sent.clear()
    sync(player)
    assert sent == []  # niente e' cambiato
    ch.hit_points_current = 10
    sync(player)
    assert [n for n, _ in sent] == ["Char.Vitals"]
    sent.clear()
    player.gmcp_supports.add("room.info")
    sync(player)
    assert sent == [("Room.Info", {"num": 1, "name": "Piazza", "area": "Z", "environment": "city", "details": [], "exits": {}, "doors": {}})]


def test_sync_include_i_pacchetti_delle_estensioni_e_i_campi_in_piu_dei_vitali() -> None:
    from pachimud import hooks
    from pachimud.server.gmcp.sync import sync

    player, ch, _ = _player()
    player.gmcp_supports = {"regfake.info", "char"}  # un pacchetto di un'estensione va nominato
    hooks.GMCP_PACKAGES["Regfake.Info"] = lambda p: {"ok": 1}
    hooks.VITALS_FIELDS["prova"] = lambda c: {"extra": 5}
    try:
        sync(player)
    finally:
        del hooks.GMCP_PACKAGES["Regfake.Info"], hooks.VITALS_FIELDS["prova"]
    data = dict(player.writer.sent)  # type: ignore[attr-defined]
    assert data["Regfake.Info"] == {"ok": 1} and data["Char.Vitals"]["extra"] == 5


def test_progresso_verso_il_livello_e_morte() -> None:
    from pachimud.server.gmcp.payloads import char_vitals

    player, ch, _ = _player()
    assert char_vitals(ch).nl == 0  # senza classe
    ch.player_class = SimpleNamespace(exp_per_level=[0, 1000, 3000, 7000])
    ch.level, ch.experience = 1, 2000
    assert char_vitals(ch).nl == 50
    ch.level = 3
    assert char_vitals(ch).nl == 0  # al massimo
    player.send_char_died()
    assert player.writer.sent == []  # il client non ha chiesto `Char`  # type: ignore[attr-defined]
    player.gmcp_supports = {"char"}
    player.send_char_died()
    assert player.writer.sent == [("Char.Died", {"corpse": True})]  # type: ignore[attr-defined]


def test_i_pacchetti_su_richiesta_vanno_nominati_non_basta_il_genitore() -> None:
    from pachimud.server.gmcp.supports import package_wanted

    assert package_wanted("Char.Vitals", {"char"}) and package_wanted("Room.Info", {"room"}) and package_wanted("Core.Ping", set())
    assert not package_wanted("Char.Attributes", {"char"}) and package_wanted("Char.Attributes", {"char.attributes"})
    assert not package_wanted("Room.Info", {"char"})


def test_attributi_resistenze_e_ora_di_gioco() -> None:
    from pachimud.server.gmcp.payloads import char_attributes, char_resistances, world_clock
    from pachimud.server.gmcp.sync import sync
    from pachimud.weather.clock import GameTime

    player, ch, _ = _player()
    player.gmcp_supports = {"char.attributes", "char.resistances", "world.clock", "world.sky"}
    player.server.game_time = lambda: GameTime(hours=14, day=14, month=16, year=1233)
    player.server.weather = SimpleNamespace(sky=2)
    player.server.i18n = SimpleNamespace(t=lambda key, lang, **a: f"<{key}>")
    player.language = None
    ch.strength = 17
    assert char_attributes(ch).model_dump(by_alias=True)["str"] == 17
    assert char_resistances(ch).model_dump() == {"resist": [], "immune": []}
    sync(player)
    data = dict(player.writer.sent)  # type: ignore[attr-defined]
    assert sorted(data) == ["Char.Attributes", "Char.Resistances", "World.Clock", "World.Sky"]
    assert data["World.Clock"] == {"hour": 14, "day": 15, "month": 17, "mon": "<weather.months.16>", "year": 1233, "phase": "afternoon"}
    assert data["World.Sky"] == {"sky": "rain"} and data["Char.Attributes"]["str"] == 17
    assert [world_clock(GameTime(hours=h, day=0, month=8, year=1), "m").phase for h in (3, 5, 8, 13, 19, 22)] == [
        "night", "dawn", "morning", "afternoon", "evening", "night"]  # nel mese 8 del calendario di serie l'alba e' alle 5 e il tramonto alle 20


def test_room_wrongdir_quando_non_c_e_l_uscita() -> None:
    from pachimud.command.movement import move

    player, ch, _ = _player()
    player.gmcp_supports = {"room"}
    player.language = None
    player.server.i18n = SimpleNamespace(t=lambda key, lang, **a: key)
    player.write = lambda *a, **k: None
    move(ch, "north")
    assert player.writer.sent == [("Room.WrongDir", "n")]  # type: ignore[attr-defined]


def test_elenco_dei_canali_e_testo_senza_colori() -> None:
    from pachimud.server.colors import escape_colors, strip_colors
    from pachimud.server.gmcp.comm import channel_list
    from pachimud.server.gmcp.supports import package_wanted

    assert strip_colors("{R}[{W}Luca{R}] grida '{x}ciao'{x} {nonuncolore}") == "[Luca] grida 'ciao' {nonuncolore}"
    assert strip_colors(escape_colors("{R}io")) == "{R}io"  # i tag scritti da un giocatore restano com'erano
    player, ch, _ = _player()
    player.language = None
    player.server.i18n = SimpleNamespace(t=lambda key, lang, **a: f"<{key}>")
    assert [c["name"] for c in channel_list(player)] == ["say", "tell", "shout", "gossip", "auction"]
    assert channel_list(player)[0] == {"name": "say", "caption": "<gmcp.channel.say>", "command": "say"}
    assert package_wanted("Comm.Channel.Text", {"comm.channel"}) and not package_wanted("Comm.Channel.Text", {"comm"})
