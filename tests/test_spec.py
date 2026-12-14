"""Le `spec_proc`: registro, campo `spec:`, catalogo, `validate` (`spec-unknown`, `spec-field-missing`, `spec-inert`) e `specs.json`."""

import json
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud import registries, spec
from pachimud.config.json_schema import DEFAULT_OUT_DIR
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.content import validate_content
from pachimud.object.schema.loader_object import LoaderObjectsFile
from pachimud.spec import registry
from pachimud.spec.catalog import KINDS, catalog, catalog_dict, status
from pachimud.zone.room.schema.loader_room import RoomProto


@pytest.fixture
def temp_specs():
    """Toglie dal registro le spec registrate dal test."""
    before = {k: dict(v) for k, v in registry._REGISTRY.items()}
    yield
    for kind in before:
        registry._REGISTRY[kind].clear()
        registry._REGISTRY[kind].update(before[kind])


def test_the_catalog_has_every_spec_with_a_status() -> None:
    sizes = {kind: len(catalog(kind)) for kind in KINDS}
    assert sizes == {"mob": 30, "object": 1, "room": 2}  # i 105 segnaposto inerti sono usciti (docs/segnaposto-inerti.md)
    assert "guardia_cittadina" in catalog("mob") and "guarnigione" in catalog("room") and "kraken" not in catalog("mob")
    assert {i.status for k in KINDS for i in catalog(k).values()} == {"implemented", "alias", "inert"}
    assert status("mob", "negoziante") == "alias" and status("mob", "kraken") is None and catalog("mob")["fabbro"].status == "inert" and status("mob", "nope") is None
    assert all(i.it and i.en for k in KINDS for i in catalog(k).values())


def test_specs_json_is_in_step_with_the_catalog() -> None:
    assert json.loads((DEFAULT_OUT_DIR / "specs.json").read_text(encoding="utf-8")) == catalog_dict()


def test_the_spec_field_is_optional_on_mobs_objects_and_rooms() -> None:
    room = RoomProto(vnum=1, name="a", description="d", spec="eco")
    obj = LoaderObjectsFile.model_validate({"objects": [{"object_type": "TRASH", "vnum": 1, "keywords": "k", "short_description": "s",
                                                         "long_description": "l", "spec": "bacheca"}]}).objects[0]
    assert room.spec == "eco" and obj.spec == "bacheca" and RoomProto(vnum=2, name="a", description="d").spec is None


def test_a_registered_spec_receives_pulse_enter_and_command_events(temp_specs: None) -> None:
    seen: list[tuple[str, str]] = []

    @spec.object_special("t_object")
    def t_object(obj: Any, event: str, **ctx: Any) -> bool:
        seen.append(("object", event))
        return event == "command"

    @spec.room_special("t_room")
    def t_room(room: Any, event: str, **ctx: Any) -> bool:
        seen.append(("room", event))
        return False

    obj = NS(proto=NS(spec="t_object"), contents=[])
    room = NS(spec="t_room", characters_present=[], objects_present=[obj])
    who = NS(inventory=[], equipped={})
    srv = NS(zone_manager=NS(rooms={1: room}))
    spec.pulse(srv)
    assert spec.room_event(room, "enter", who=who) is False
    assert spec.room_event(room, "command", who=who, name="push", args=[]) is True  # l'oggetto consuma il comando
    assert seen == [("room", "pulse"), ("object", "pulse"), ("room", "enter"), ("object", "enter"), ("room", "command"), ("object", "command")]


def test_a_broken_spec_is_logged_and_does_not_stop_the_round(temp_specs: None) -> None:
    @spec.room_special("t_broken")
    def broken(room: Any, event: str, **ctx: Any) -> bool:
        raise RuntimeError("boom")

    assert spec.run("room", NS(spec="t_broken"), "pulse") is False
    assert spec.run("room", NS(spec=None), "pulse") is False and spec.run("room", NS(spec="eco"), "pulse") is False


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory):
    """Una zona con spec sconosciute, alias senza campo, spec inerti e spec buone."""
    registries.unregister_module("pachimud.extras.invasion")  # `fabbro` e `guarnigione` sono riservate alle estensioni: spente sono inerti
    registries.unregister_module("pachimud.extras.bounty")
    root = tmp_path_factory.mktemp("spec")
    zone = root / "zones" / "zs"
    zone.mkdir(parents=True)
    (zone / "zone.yaml").write_text("zone_id: zs\nvnum: 7200\nname: zs\nbuilder: t\nbottom_vnum: 720000\ntop_vnum: 720099\n")
    (zone / "rooms.yaml").write_text("rooms:\n  - {vnum: 720000, name: a, description: d, spec: guarnigione}\n  - {vnum: 720001, name: b, description: d, spec: banca, flags: [BANK]}\n"
                                     "  - {vnum: 720002, name: c, description: d, spec: banca}\n")
    base = "short_description: m, long_description: m, detailed_description: m, thac0: 20, hp_dice: 1d8+1, damage_dice: 1d4+0, level: 5, armor_class: 5"
    (zone / "mobs.yaml").write_text(
        f"""mobs:
  - {{vnum: 720010, keywords: m, {base}, spec: guardia_citadina}}
  - {{vnum: 720011, keywords: n, {base}, spec: postino}}
  - {{vnum: 720012, keywords: o, {base}, spec: postino, postmaster: true}}
  - {{vnum: 720014, keywords: q, {base}, spec: fabbro}}
"""
    )
    (zone / "objects.yaml").write_text("objects:\n  - {vnum: 720020, object_type: BOARD, keywords: o, short_description: o, long_description: o, spec: bacheca}\n")
    return validate_content([PACKAGED_DEFINITIONS, root], "en", inert=True), zone


def _by(report: Any, code: str) -> list[Any]:
    return [i for i in report.issues if i.code == code]


def test_validate_reports_unknown_specs_as_errors_with_a_suggestion_and_line(built: Any) -> None:
    report, zone = built
    unknown = _by(report, "spec-unknown")
    assert len(unknown) == 1 and unknown[0].level == "error" and "intendevi guardia_cittadina?" in unknown[0].message
    assert unknown[0].file == str(zone / "mobs.yaml") and unknown[0].line == 2


def test_validate_checks_the_field_an_alias_needs(built: Any) -> None:
    messages = [i.message for i in _by(built[0], "spec-field-missing")]
    assert len(messages) == 2 and any("mob 720011" in m and "postmaster" in m for m in messages) and any("stanza 720002" in m and "flag:BANK" in m for m in messages)


def test_validate_reports_inert_specs_only_when_asked(built: Any) -> None:
    text = " ".join(i.message for i in _by(built[0], "spec-inert"))
    assert "room guarnigione" in text and "mob fabbro" in text and "postino" not in text and "bacheca" not in text
    quiet = validate_content([PACKAGED_DEFINITIONS, Path(built[1]).parents[1]], "en")
    assert not _by(quiet, "spec-inert") and _by(quiet, "spec-unknown")
