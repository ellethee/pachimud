"""Catalogo dei flag, `validate` (flag, valori, negozi) e le stanze `NO_DEATH` e `NO_STEAL`."""

import json
from pathlib import Path
from typing import Any

import pytest
from test_combat import mob

from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.config.json_schema import DEFAULT_OUT_DIR
from pachimud.content import validate_content
from pachimud.content.flags import KINDS, catalog, catalog_dict, lookup, suggest


def test_the_catalog_knows_names_aliases_and_what_is_implemented() -> None:
    assert lookup("mob", "stay-zone") == lookup("mob", "STAY_AREA") and lookup("mob", "STAY_ZONE") is not None
    assert lookup("object_extra", "no_drop").name == "NODROP"  # type: ignore[union-attr]
    assert lookup("room", "NOMAGIK") is None
    assert suggest("room", "NOMAGIK") == "NO_MAGIC" and suggest("mob", "SENTNEL") == "SENTINEL" and suggest("room", "zzzzzz") is None
    assert catalog("room")["NO_DEATH"].implemented and "LARGE" not in catalog("room")  # inerti tolti: docs/segnaposto-inerti.md
    assert all(f.it and f.en for kind in KINDS for f in catalog(kind).values())


def test_flags_json_is_in_step_with_the_catalog() -> None:
    assert json.loads((DEFAULT_OUT_DIR / "flags.json").read_text(encoding="utf-8")) == catalog_dict()


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory):
    """Una zona con flag sbagliati, valori fuori scala e negozi che non vanno."""
    root = tmp_path_factory.mktemp("flags")
    zone = root / "zones" / "zf"
    zone.mkdir(parents=True)
    (zone / "zone.yaml").write_text("zone_id: zf\nvnum: 7100\nname: zf\nbuilder: t\nbottom_vnum: 710000\ntop_vnum: 710099\n")
    (zone / "rooms.yaml").write_text("rooms:\n  - {vnum: 710000, name: a, description: d, flags: [NOMAGIK, NO_MOB, dark, no-steal]}\n  - {vnum: 710001, name: b, description: d}\n")
    base = "short_description: m, long_description: m, detailed_description: m, thac0: 20, hp_dice: 1d8+1, damage_dice: 1d4+0"
    (zone / "mobs.yaml").write_text(
        f"""mobs:
  - {{vnum: 710010, keywords: m, {base}, level: 999, armor_class: 5, flags: [SENTNEL, STAY-ZONE, SCAVENGER]}}
  - {{vnum: 710011, keywords: n, {base}, level: 5, armor_class: 5, alignment: 5000,
     shop: {{produces: [710020, 710020, 710020, 710020, 710020, 710020], profit_buy: 1.0, profit_sell: 2.0, open1: 30, room: 710001}}}}
"""
    )
    (zone / "objects.yaml").write_text("objects:\n  - {vnum: 710020, object_type: TRASH, keywords: o, short_description: o, long_description: o, weight: 99999, extra_flags: [GLOW, BOGUS]}\n")
    (zone / "resets.yaml").write_text("resets:\n  mobs:\n    - {mob_vnum: 710011, max_existing: 1, room_vnum: 710000, room_limit: 1}\n")
    return validate_content([PACKAGED_DEFINITIONS, root], "en", inert=True), zone


def _by(report: Any, code: str) -> list[Any]:
    return [i for i in report.issues if i.code == code]


def test_validate_reports_unknown_flags_with_a_suggestion_and_the_line(built) -> None:
    report, zone = built
    unknown = {i.message.split("'")[1]: i for i in _by(report, "flag-unknown")}
    assert set(unknown) == {"NOMAGIK", "SENTNEL", "BOGUS"}
    assert "intendevi NO_MAGIC?" in unknown["NOMAGIK"].message and "intendevi SENTINEL?" in unknown["SENTNEL"].message
    assert unknown["NOMAGIK"].file == str(zone / "rooms.yaml") and unknown["NOMAGIK"].line == 2
    assert all(i.level == "warning" for i in unknown.values())


def test_validate_reports_inert_flags_only_when_asked_and_accepts_aliases(built, tmp_path: Path) -> None:
    layer = tmp_path / "inerte"  # nessun flag e' piu' inerte: uno strato ne finge uno (`implemented: false`)
    (layer / "tables").mkdir(parents=True)
    (layer / "tables" / "flags.yaml").write_text("object_extra:\n  GLOW: {implemented: false}\n")
    report = validate_content([PACKAGED_DEFINITIONS, Path(built[1]).parents[1], layer], "en", inert=True)
    inert = {i.message.split()[2] for i in _by(report, "flag-inert")}
    assert {"GLOW"} <= inert and not {"NO_MOB", "SCAVENGER", "STAY_ZONE", "NO_STEAL", "DARK"} & inert  # i mob vivi li leggono (STAY-ZONE e' uno dei nomi di STAY_ZONE)
    quiet = validate_content([PACKAGED_DEFINITIONS, Path(built[1]).parents[1], layer], "en")
    assert not _by(quiet, "flag-inert")
    assert catalog("object_extra")["GLOW"].implemented  # finita la validazione il catalogo torna quello di serie


def test_validate_reports_values_out_of_scale(built) -> None:
    report, zone = built
    messages = [i.message for i in _by(report, "value-range")]
    assert any("level 999" in m for m in messages) and any("alignment 5000" in m for m in messages) and any("weight 99999" in m for m in messages)
    assert next(i for i in _by(report, "value-range") if "level 999" in i.message).line == 2


def test_validate_reports_shop_limits_hours_arbitrage_and_keeper_room(built) -> None:
    report, _ = built
    for code in ("shop-limit", "shop-hours", "shop-arbitrage", "shop-keeper-room"):
        assert _by(report, code), code
    assert "stanze [710000]" in _by(report, "shop-keeper-room")[0].message


def test_the_packaged_shops_have_no_shop_warnings() -> None:
    report = validate_content([PACKAGED_DEFINITIONS], "en")
    assert not [i for i in report.issues if i.code.startswith(("shop-", "flag-unknown"))]


def test_a_no_death_room_saves_from_dying_and_gives_no_experience(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    room.flags = ["NO_DEATH"]
    fled: list[Any] = []
    monkeypatch.setattr("pachimud.fight.combat.flee", lambda ch: fled.append(ch) or True)
    from types import SimpleNamespace

    player = SimpleNamespace(t=lambda key, **_: key, send_message=lambda _: None, show_room=lambda **_: None)
    pg = Character(srv=world, player=player, hit_points_current=3, hit_points_max=20)  # type: ignore[arg-type]
    pg.room = room
    assert pg.take_damage(10) is False
    assert pg.hit_points_current == 10 and pg.position == Position.STANDING and fled == [pg] and pg in room.characters_present
    room.flags = ["no-death"]  # anche scritto in minuscolo, e per un mob
    orc = mob(world, room, gold=0)
    orc.hit_points_current = 0
    orc.die()
    assert not orc.is_dead and orc.hit_points_current == 5
    room.flags = []
    assert orc.take_damage(10) and orc.is_dead


def test_a_no_steal_room_stops_the_thief(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.command.thief_skills import steal_cmd

    world, room, _ = fake_world
    room.flags = ["NO_STEAL"]
    thief = Character(srv=world, name="Ladro", dexterity=10, class_levels={"thief": 8}, level=8, skill_percentages={"steal": 100})  # type: ignore[arg-type]
    thief.room = room
    victim = mob(world, room, gold=500)
    victim.position = Position.SLEEPING
    victim.name, victim.keywords = "un orco", "orco"
    monkeypatch.setattr("pachimud.command.thief_skills.randint", lambda a, b: 1)
    steal_cmd(thief, "coins", "orco")
    assert thief.gold == 0 and victim.gold == 500
    room.flags = []
    thief.wait_until = 0.0
    steal_cmd(thief, "coins", "orco")
    assert thief.gold > 0


def test_steal_respects_peaceful_and_linkdead(fake_world: Any, monkeypatch: Any) -> None:
    """D21: in una stanza PEACEFUL o contro un link dead `steal` non ruba."""
    from pachimud.command.thief_skills import steal_cmd

    world, room, _ = fake_world
    thief = Character(srv=world, name="Ladro", dexterity=10, class_levels={"thief": 8}, level=8, skill_percentages={"steal": 100})  # type: ignore[arg-type]
    thief.room = room
    victim = mob(world, room, gold=500)
    victim.position = Position.SLEEPING
    victim.name, victim.keywords = "un orco", "orco"
    monkeypatch.setattr("pachimud.command.thief_skills.randint", lambda a, b: 1)
    room.flags = ["PEACEFUL"]
    steal_cmd(thief, "coins", "orco")
    assert thief.gold == 0 and victim.gold == 500
    room.flags = []
    victim.is_mob = False  # un giocatore senza connessione
    victim.player = None  # type: ignore[assignment]
    steal_cmd(thief, "coins", "orco")
    assert thief.gold == 0 and victim.gold == 500
