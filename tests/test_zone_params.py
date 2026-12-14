"""Parametri di zona: `difficulty`, `civilized`, `email`, `max_level` e `reset_mode`."""

from types import SimpleNamespace as NS

from pachimud.character.character import Character
from pachimud.character.speech import always_understands
from pachimud.command.movement import zone_access_error
from pachimud.zone.enums import ZoneResetMode
from pachimud.zone.manager import ZoneManager
from pachimud.zone.schema.loader_zone import LoaderZone
from pachimud.zone.zone import Zone


def _in(room: NS, name: str = "A", level: int = 20) -> Character:
    """Un personaggio che si trova in `room` (una stanza finta)."""
    ch = Character(name=name, level=level)
    ch.srv, ch.current_room_vnum = NS(room=lambda vnum: room), 1  # type: ignore[assignment]
    return ch


def test_i_campi_nuovi_sono_facoltativi_e_si_leggono() -> None:
    base = dict(zone_id="z", vnum=1, name="z", builder="b", bottom_vnum=1, top_vnum=9)
    z = LoaderZone.model_validate(base)
    assert (z.email, z.difficulty, z.civilized) == ("", "", False)
    z = LoaderZone.model_validate({**base, "email": "a@b.c", "difficulty": "media", "civilized": True})
    assert (z.email, z.difficulty, z.civilized) == ("a@b.c", "media", True)


def test_max_level_respinge_chi_entra_a_piedi_da_un_altra_zona() -> None:
    low, high = Zone(vnum=1, max_level=10), Zone(vnum=2, max_level=50)
    hero = _in(NS(vnum=5, zone=high, is_void=False))
    assert zone_access_error(hero, NS(zone=low)) == "zone_level"  # type: ignore[arg-type]
    assert zone_access_error(hero, NS(zone=high)) is None  # type: ignore[arg-type]
    assert zone_access_error(_in(NS(vnum=6, zone=low, is_void=False)), NS(zone=low)) is None  # chi e' gia' dentro non e' cacciato  # type: ignore[arg-type]
    assert zone_access_error(_in(NS(vnum=5, zone=high, is_void=False), "B", 60), NS(zone=low)) is None  # un immortale entra  # type: ignore[arg-type]


def test_in_una_zona_civilizzata_tutti_si_capiscono() -> None:
    orc = Character(name="O", level=5)
    assert always_understands(_in(NS(vnum=1, zone=Zone(vnum=1, civilized=True), is_void=False), "E", 5), orc)
    assert not always_understands(_in(NS(vnum=2, zone=Zone(vnum=2), is_void=False), "E", 5), orc)


def test_reset_mode_sempre_solo_a_zona_vuota_mai(monkeypatch) -> None:
    """`ALWAYS` resetta scaduto il tempo; `EMPTY` solo senza giocatori dentro (e aspetta); `NEVER` mai (solo all'avvio)."""
    player = NS(is_mob=False)
    rooms = {"empty": {1: NS(characters_present=[])}, "busy": {1: NS(characters_present=[player])}}
    zm = ZoneManager(srv=NS())  # type: ignore[arg-type]
    done: list[int] = []
    monkeypatch.setattr(ZoneManager, "reset_zone", lambda self, zone, first=False: done.append(zone.vnum))
    zones = {
        1: Zone(vnum=1, rooms=rooms["busy"], lifespan_minutes=1, reset_mode=ZoneResetMode.ALWAYS),  # type: ignore[arg-type]
        2: Zone(vnum=2, rooms=rooms["busy"], lifespan_minutes=1, reset_mode=ZoneResetMode.EMPTY),  # type: ignore[arg-type]
        3: Zone(vnum=3, rooms=rooms["empty"], lifespan_minutes=1, reset_mode=ZoneResetMode.EMPTY),  # type: ignore[arg-type]
        4: Zone(vnum=4, rooms=rooms["empty"], lifespan_minutes=1, reset_mode=ZoneResetMode.NEVER),  # type: ignore[arg-type]
    }
    zm.zones = zones
    for _ in range(3):
        zm.update_zones()
    assert sorted(done) == [1, 3]  # ALWAYS anche con giocatori; EMPTY solo se vuota; la piena e NEVER mai
    zones[2].rooms[1].characters_present.clear()  # il giocatore esce: la zona che aspettava si resetta subito
    zm.update_zones()
    assert 2 in done and 4 not in done
