"""Tempo di gioco, meteo e luce globale (anche il buio all'aperto)."""

import pytest
from fakes import NS as SimpleNamespace
from typing import Any, cast

from pachimud.character.light import is_dark
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.i18n import Translator
from pachimud.weather import GameTime, Weather, mud_time_passed, set_weather
from pachimud.weather.state import SKY_CLOUDLESS, SKY_RAINING
from pachimud.zone.room.enums import SectorType
from pachimud.zone.room.room import Room

EPOCH = 650336715


def room(flags=(), sector=SectorType.FIELD) -> Room:
    """Una stanza finta con solo cio' che serve alla luce."""
    return cast(Room, SimpleNamespace(flags=list(flags), sector_type=sector, characters_present=[]))


def test_mud_time_from_epoch() -> None:
    assert mud_time_passed(EPOCH, EPOCH) == GameTime(0, 0, 0, 0)
    assert mud_time_passed(EPOCH + 75 * 5, EPOCH).hours == 5
    now = mud_time_passed(EPOCH + 75 * (24 * 35 * 17 + 24 * 36 + 13), EPOCH)  # 1 anno, 1 mese, 1 giorno, 13 ore
    assert (now.year, now.month, now.day, now.hours) == (1, 1, 1, 13)
    assert now.weekday == (35 + 1 + 1) % 7


def test_sun_and_moon_events_move_the_light_level() -> None:
    w = Weather.start(GameTime(12, 0, 8, 0))  # mese 8: alba 5, tramonto 20
    assert w.light_level == 4 and (w.sun_rise, w.sun_set) == (5, 20)
    w.sky = SKY_CLOUDLESS
    w.pressure = 1010  # il tempo non cambia in questo test
    keys = [e.key for e in w.update(GameTime(21, 0, 8, 0))]
    assert "weather.sun_set" in keys and "weather.night" in keys and w.light_level == 0
    w.update(GameTime(22, 0, 8, 0))
    assert w.light_level in (1, 2)  # sorge la luna
    w.update(GameTime(6, 1, 8, 0))  # attraversa la mezzanotte, alba (5) e giorno (6)
    assert w.light_level == 4 and w.moontype >= 1


def test_is_dark_outdoors_follows_the_light_level_and_sector() -> None:
    w = Weather(light_level=0)
    set_weather(w)
    try:
        assert is_dark(room()) and is_dark(room(sector=SectorType.FOREST))
        assert not is_dark(room(["INDOORS"])) and not is_dark(room(["DEATH"])) and not is_dark(room(["BRIGHT"]))
        w.light_level = 1
        assert not is_dark(room()) and is_dark(room(sector=SectorType.FOREST))  # la foresta e' piu' buia
        w.light_level = 4
        assert not is_dark(room(sector=SectorType.FOREST)) and is_dark(room(["DARK"]))
    finally:
        set_weather(None)


def test_weather_change_follows_pressure() -> None:
    w = Weather(pressure=960, sky=SKY_CLOUDLESS, month=5)
    assert [e.key for e in w.change_weather(1)] == ["weather.sky.1"] and w.sky == 1
    events = w.change_weather(2)
    assert w.sky == SKY_RAINING and {e.scope for e in events} == {"desert", "arctic", "other"}
    assert events[0].key == "weather.sky.2.warm.desert"
    w.month = 0
    assert w.change_weather(2)[2].key == "weather.sky.2.cold.other"
    w.change_weather(3)
    assert w.sky == SKY_CLOUDLESS
    w.sky, w.pressure, w.change = 1, 960, -12  # bassa pressione: nuvoloso -> pioggia
    assert any(e.key.startswith("weather.sky.2.") for e in w._weather_change()) and w.sky == SKY_RAINING
    assert 960 <= w.pressure <= 1040


def test_weather_texts_exist_in_both_languages() -> None:
    tr = Translator.load([PACKAGED_DEFINITIONS / "locales"], "en")
    for lang in ("it", "en"):
        for key in ("weather.months.16", "weather.weekdays.6", "weather.sky.5.cold.arctic", "weather.moon_rise", "weather.month.4"):
            assert tr.has(key) and tr.t(key, lang, phase="x") != key


def test_darkcity_is_dark_like_forest_and_glow_objects_are_seen() -> None:
    from pachimud.character.light import can_see_obj, put_out_underwater
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import GenericProto, LightProto
    from pachimud.object.enums import ObjectWearPosition as P

    w = Weather(light_level=1)
    set_weather(w)
    try:
        assert is_dark(room(sector=SectorType.DARKCITY))
        plain = Object(GenericProto(vnum=1, object_type="TRASH", keywords="x", short_description="x", long_description="x"))
        glow = Object(GenericProto(vnum=2, object_type="TRASH", keywords="x", short_description="x", long_description="x", extra_flags=["GLOW"]))
        dark = room(["DARK"])
        ch = SimpleNamespace(room=dark, equipped={}, is_affected=lambda f: False)
        dark.characters_present.append(cast(Any, ch))
        assert not can_see_obj(ch, plain) and can_see_obj(ch, glow)
        lamp = Object(LightProto(vnum=3, object_type="LIGHT", hours=5, keywords="t", short_description="t", long_description="t"))
        ch.equipped[P.LIGHT] = lamp
        assert can_see_obj(ch, plain)
        assert not put_out_underwater(ch)
        ch.room = room(sector=SectorType.UNDERWATER)
        assert put_out_underwater(ch) and lamp.state["hours"] == 0
    finally:
        set_weather(None)


def test_eclipse_stops_the_sun_and_calendar_signals_fire() -> None:
    from pachimud.weather import events

    w = Weather.start(GameTime(5, 0, 8, 0))
    w.set_eclipse(True)
    assert w.light_level == 0
    w.update(GameTime(8, 0, 8, 0))
    assert w.light_level == 0  # il sole sorge (alba 5) ma l'eclissi tiene il buio
    w.set_eclipse(False)
    w2 = Weather.start(GameTime(23, 5, 3, 0))  # giorno 5 -> 6 a mezzanotte
    w2.update(GameTime(0, 6, 3, 0))
    assert w2.signals == ["week"]
    w3 = Weather.start(GameTime(23, 34, 3, 0))  # ultimo giorno del mese 3 -> inizia il 4 (primavera)
    w3.update(GameTime(0, 0, 4, 0))
    assert w3.signals == ["month", "spring"]
    seen: list[object] = []
    events.subscribe("spring", seen.append)
    events.emit("spring", "srv")
    assert seen == ["srv"]
    events._listeners["spring"].clear()


def test_room_climate_overrides_the_zone_and_is_inherited_when_unset() -> None:
    from pydantic import ValidationError

    from pachimud.zone.room.schema.loader_room import RoomProto
    from pachimud.zone.zone import Zone

    def proto(**kw: Any) -> RoomProto:
        return RoomProto(vnum=1, name="r", description="d", **kw)

    zone = Zone(climate="desert")
    inherits, own = Room.load_from_proto(proto()), Room.load_from_proto(proto(climate="arctic"))
    inherits.zone = own.zone = zone
    assert inherits.climate is None and inherits.effective_climate == "desert"
    assert own.effective_climate == "arctic"
    assert Room.load_from_proto(proto()).effective_climate == "temperate"  # senza zona
    with pytest.raises(ValidationError):
        proto(climate="swamp")


def test_send_weather_uses_the_room_climate_not_only_the_zone() -> None:
    from pachimud.server.pachimud_server import PachimudServer
    from pachimud.weather.state import Event
    from pachimud.zone.zone import Zone

    zone = Zone(climate="desert")
    got: dict[str, list[str]] = {"a": [], "b": []}

    def player(name: str, climate: str | None) -> Any:
        r = Room(sector_type=SectorType.FIELD, climate=climate, zone=zone)
        ch = SimpleNamespace(room=r)
        return SimpleNamespace(character=ch, t=lambda key, **kw: key, send_message=got[name].append)

    srv = SimpleNamespace(pcs={"a": player("a", None), "b": player("b", "arctic")})
    PachimudServer.send_weather(cast(Any, srv), [Event("sand", "desert"), Event("snow", "arctic")])
    assert got == {"a": ["sand"], "b": ["snow"]}  # a eredita il deserto, b ha una stanza polare dentro la zona deserta


def _world_calendar(tmp_path: Any, text: str) -> Any:
    """Un mondo con un suo `tables/calendar.yaml`."""
    (tmp_path / "tables").mkdir(exist_ok=True)
    (tmp_path / "tables" / "calendar.yaml").write_text(text)
    return tmp_path


_TWELVE_MONTHS = """
months_per_year: 12
days_per_month: 30
days_per_week: 5
month_messages: [0]
seasons: [{month: 3, signal: spring}, {month: 9, signal: winter}]
daylight: [{first: 0, last: 11, sun_rise: 6, sun_set: 18}]
warm_months: {first: 3, last: 8}
low_pressure_months: {first: 9, last: 11}
calm_start_months: {first: 6, last: 10}
"""


def test_un_mondo_con_un_anno_di_dodici_mesi(tmp_path: Any) -> None:
    """Mesi, giorni, settimana, stagioni e alba/tramonto vengono dal calendario del mondo, non dal codice; poi tornano quelli di serie."""
    from pachimud.config import tables
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.weather.calendar import calendar

    before = tables.current_roots()
    try:
        tables.apply_tables([PACKAGED_DEFINITIONS, _world_calendar(tmp_path, _TWELVE_MONTHS)])
        now = mud_time_passed(EPOCH + 75 * (24 * 30 * 12 + 24 * 31 + 13), EPOCH)  # 1 anno, 1 mese, 1 giorno, 13 ore
        assert (now.year, now.month, now.day, now.hours) == (1, 1, 1, 13) and now.weekday == (30 + 1 + 1) % 5
        w = Weather.start(GameTime(12, 28, 11, 0))
        assert (w.sun_rise, w.sun_set) == (6, 18)
        w.update(GameTime(1, 29, 11, 0))  # comincia l'ultimo giorno (indice 29): chiude la settimana da 5
        assert w.signals == ["week"]
        w.update(GameTime(0, 0, 0, 1))  # a mezzanotte il mese 11 diventa il mese 0 (non il 12)
        assert w.month == 0 and w.signals == ["week", "month"]
        assert calendar.secs_per_year == 24 * 30 * 12 * 60
    finally:
        tables.apply_tables(before)
    assert calendar.months_per_year == 17 and calendar.season_signal(16) == "winter"


def test_un_calendario_incoerente_e_rifiutato() -> None:
    """Un mese senza alba e tramonto, o in due intervalli, o una stagione che non esiste, non entra."""
    import pytest
    from pydantic import ValidationError

    from pachimud.weather.calendar import Calendar, calendar

    base = {**calendar.model_dump(include={"moon", "pressure", "night"}), "hours_per_day": 24, "days_per_month": 30, "months_per_year": 4, "days_per_week": 7, "played_secs_per_hour": 60, "month_messages": [],
            "seasons": [], "daylight": [{"first": 0, "last": 3, "sun_rise": 6, "sun_set": 18}], "warm_months": {"first": 0, "last": 3},
            "low_pressure_months": {"first": 0, "last": 3}, "calm_start_months": {"first": 0, "last": 3}}
    assert Calendar.model_validate(base).sun_hours(3) == (6, 18)
    moon = calendar.moon.model_dump()
    for change in ({"moon": {**moon, "rise_hour": 30}}, {"moon": {**moon, "bright": {"first": 5, "last": 40}}},
                   {"daylight": [{"first": 0, "last": 2, "sun_rise": 6, "sun_set": 18}]},  # il mese 3 senza luce
                   {"daylight": [*base["daylight"], {"first": 3, "last": 3, "sun_rise": 6, "sun_set": 18}]},  # il mese 3 due volte
                   {"seasons": [{"month": 1, "signal": "monsoon"}]}, {"month_messages": [4]}, {"warm_months": {"first": 2, "last": 9}}):
        with pytest.raises(ValidationError):
            Calendar.model_validate({**base, **change})


def test_validate_cerca_i_testi_del_calendario(tmp_path: Any) -> None:
    """Un anno con piu' mesi di quelli che i cataloghi nominano da' un avviso per ogni lingua."""
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.content import validate_content

    text = _TWELVE_MONTHS.replace("months_per_year: 12", "months_per_year: 18").replace("last: 11", "last: 17").replace("last: 8", "last: 8")
    report = validate_content([PACKAGED_DEFINITIONS, _world_calendar(tmp_path, text)])
    missing = [i.message for i in report.issues if i.code == "catalog-missing" and "calendario" in i.message]
    assert any("weather.months.17" in m for m in missing) and not any("weather.months.16" in m for m in missing)


def test_la_luna_e_la_pressione_vengono_dal_calendario(tmp_path: Any) -> None:
    """Il ciclo (e le fasi) della luna e la pressione massima sono del mondo; un ciclo piu' corto delle fasce di luce e' rifiutato."""
    import pytest
    from pydantic import ValidationError

    from pachimud.config import tables
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.weather.calendar import calendar

    assert [calendar.moon.phase(d) for d in (1, 4, 12, 20, 28, 32)] == ["new", "waxing", "full", "waning", "new", "new"]
    before = tables.current_roots()
    try:
        world = "moon: {cycle_days: 20, bright: {first: 8, last: 10}, dark_at_set: {first: 9, last: 12}, phases: [{below: 11, phase: crescent}, {below: 21, phase: gibbous}]}\n"
        tables.apply_tables([PACKAGED_DEFINITIONS, _world_calendar(tmp_path, world + "pressure: {max: 1000}\n")])
        w = Weather.start(GameTime(12, 0, 8, 0))
        w.moontype = 20
        w.update(GameTime(13, 0, 8, 0))
        w.update(GameTime(12, 1, 8, 0))  # attraversa la mezzanotte: il ciclo ricomincia da 1
        assert w.moontype == 1 and calendar.moon.phase(15) == "gibbous"
        w.pressure = 1000
        w._weather_change()
        assert w.pressure <= 1000
        with pytest.raises(ValidationError):
            tables.apply_tables([PACKAGED_DEFINITIONS, _world_calendar(tmp_path, "moon: {cycle_days: 10}\n")])
    finally:
        tables.apply_tables(before)
    assert calendar.moon.cycle_days == 32 and calendar.pressure.max == 1040
