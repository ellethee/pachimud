"""Trasporti pubblici (manuale 6.2.1): schema, giro del mezzo, `enter`/`leave`/`route` e controlli di `validate`."""

from pathlib import Path
from fakes import NS
from typing import Any

import pytest
from pydantic import ValidationError

from pachimud.command.registry import COMMANDS
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.content import validate_content
from pachimud.transport import service
from pachimud.transport.schema import LoaderTransport, LoaderTransportsFile

from test_mob_alive import make_room, player, world  # noqa: F401 - fixture: tre stanze in fila

LINE = {"id": "l1", "name": "Linea 1", "vehicle_room": 9, "stops": [1, 2, 3], "stop_seconds": 2}


@pytest.fixture
def tw(world: Any, monkeypatch: pytest.MonkeyPatch) -> Any:  # noqa: F811
    """Tre fermate (1-2-3), il mezzo (stanza 9) e una linea; lo spostamento di un personaggio si riduce a `room.enter`."""
    rooms = world.rooms
    for n, room in rooms.items():
        room.name = f"Fermata {n}"
    rooms[9] = make_room(9, flags=["TRANSPORT"])
    rooms[9].name = "Carrozza"
    world.srv.transport_lines = {"l1": service.Line(LoaderTransport(**LINE), wait=2)}

    def move(self: Any, vnum: int, direction: str | None = None) -> None:
        rooms[vnum].enter(self)

    monkeypatch.setattr("pachimud.character.character.Character.move_to_room", move)
    return world


def test_schema_needs_two_stops_and_a_separate_vehicle() -> None:
    assert LoaderTransport(**LINE).keywords == ""  # vuote: valgono le parole del tipo, nei cataloghi (`words.transport.<tipo>`)
    for bad in ({"stops": [1]}, {"stops": [9, 1]}, {"kind": "treno"}, {"stop_seconds": 0}):
        with pytest.raises(ValidationError):
            LoaderTransport(**{**LINE, **bad})
    assert LoaderTransportsFile().transports == []


def test_the_vehicle_goes_back_and_forth_between_stops(tw: Any) -> None:
    line = tw.srv.transport_lines["l1"]
    seen = [line.stop]
    for _ in range(12):
        service.tick(tw.srv)
        if line.stop != seen[-1]:
            seen.append(line.stop)
    assert seen[:6] == [1, 2, 3, 2, 1, 2]  # all'ultima fermata fa dietrofront
    assert "transport.arrives" in tw.rooms[2].said and "transport.stopped" in tw.rooms[9].said


def test_board_pays_the_fare_and_alight_returns_to_the_stop(tw: Any) -> None:
    line = tw.srv.transport_lines["l1"]
    line.proto.fare = 5
    hero = player(tw, 1, name="Eroe")
    COMMANDS["enter"](hero, "carrozza")
    assert hero.room is tw.rooms[1] and hero.said[-1] == "transport.no_fare"
    hero.gold = 7
    COMMANDS["enter"](hero, "carro")
    assert hero.room is tw.rooms[9] and hero.gold == 2
    for _ in range(2):
        service.tick(tw.srv)  # il mezzo va alla fermata 2
    COMMANDS["leave"](hero)
    assert hero.room is tw.rooms[2]


def test_route_shows_the_line_only_aboard(tw: Any) -> None:
    hero = player(tw, 1, name="Eroe")
    COMMANDS["route"](hero)
    assert hero.said == ["commands.transport.route.errors.not_aboard"]
    tw.rooms[9].enter(hero)
    COMMANDS["route"](hero)
    assert len(hero.said) == 1 + 1 + 3 + 1  # l'errore di prima, intestazione, tre fermate, direzione
    assert COMMANDS["percorso"] is COMMANDS["route"]


def test_validate_checks_rooms_flag_and_duplicates(tmp_path: Path) -> None:
    zone = tmp_path / "zones" / "tz"
    zone.mkdir(parents=True)
    (zone / "zone.yaml").write_text("zone_id: tz\nvnum: 7400\nname: tz\nbuilder: t\nbottom_vnum: 740000\ntop_vnum: 740099\n")
    room = "  - {vnum: %d, name: R, description: d, sector_type: CITY%s}\n"
    (zone / "rooms.yaml").write_text("rooms:\n" + room % (740000, "") + room % (740001, "") + room % (740002, ", flags: [TRANSPORT]"))
    (zone / "transports.yaml").write_text(
        "transports:\n"
        "  - {id: a, name: A, vehicle_room: 740002, stops: [740000, 740001]}\n"
        "  - {id: a, name: B, vehicle_room: 740000, stops: [740001, 749999]}\n")
    report = validate_content([PACKAGED_DEFINITIONS, tmp_path])
    codes = [i.code for i in report.issues]
    assert codes.count("transport-duplicate") == 1 and codes.count("transport-vehicle-flag") == 1 and codes.count("transport-room-missing") == 1


def test_con_il_tempo_di_viaggio_non_si_sale_ne_si_scende_fra_le_fermate(tw: Any) -> None:
    tw.srv.transport_lines["l1"] = line = service.Line(LoaderTransport(**{**LINE, "travel": 9, "legs": [2, 3]}), wait=1)
    hero, late = player(tw, 1, name="Eroe"), player(tw, 1, name="Tardi")
    COMMANDS["enter"](hero, "carrozza")
    service.tick(tw.srv)  # parte: 2 secondi di viaggio
    assert line.transit == 2 and service.line_here(tw.srv, 1) is None
    assert not service.board(late, "carrozza") and late.room is tw.rooms[1]
    COMMANDS["leave"](hero)
    assert hero.room is tw.rooms[9] and hero.said[-1] == "transport.travelling"
    service.tick(tw.srv)
    service.tick(tw.srv)
    assert line.transit == 0 and line.stop == 2
    COMMANDS["leave"](hero)
    assert hero.room is tw.rooms[2]
    for _ in range(2):
        service.tick(tw.srv)
    assert line.transit == 3  # la seconda tratta


def test_fuori_orario_il_mezzo_finisce_la_corsa_e_si_ferma_al_capolinea(tw: Any) -> None:
    hour = [6]
    tw.srv.game_time = lambda: NS(hours=hour[0])
    tw.srv.transport_lines["l1"] = line = service.Line(LoaderTransport(**{**LINE, "hours": {"open": 6, "close": 22}}), wait=2)
    hero = player(tw, 1, name="Eroe")
    for _ in range(2):
        service.tick(tw.srv)
    assert line.stop == 2
    hour[0] = 22
    assert service.board(hero, "carrozza") is False  # non e' alla fermata di chi vuole salire
    for _ in range(8):
        service.tick(tw.srv)
    assert line.stop == 3 and line.parked and "transport.service_over" in tw.rooms[9].said
    late = player(tw, 3, name="Tardi")
    COMMANDS["enter"](late, "carrozza")
    assert late.room is tw.rooms[3] and late.said[-1] == "transport.closed"
    hour[0] = 6
    for _ in range(2):
        service.tick(tw.srv)
    assert line.stop == 2 and not line.parked


def test_orari_e_tratte_sbagliati_sono_rifiutati() -> None:
    night = LoaderTransport(**{**LINE, "hours": {"open": 22, "close": 4}}).hours
    assert night is not None and night.covers(23) and night.covers(3) and not night.covers(12)
    for bad in ({"hours": {"open": 5, "close": 5}}, {"hours": {"open": 24, "close": 3}}, {"legs": [1]}, {"legs": [1, -1]}, {"travel": -1}):
        with pytest.raises(ValidationError):
            LoaderTransport(**{**LINE, **bad})


def test_le_parole_dei_mezzi_vengono_dai_cataloghi() -> None:
    """Senza `keywords` valgono le parole del tipo, unite fra le lingue (`words.transport.<tipo>`)."""
    from fakes import words_i18n

    assert {"carrozza", "coach", "carriage"} <= words_i18n().words("words.transport.coach")
    assert {"battello", "ferry", "boat"} <= words_i18n().words("words.transport.ferry")
