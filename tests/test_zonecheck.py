"""Controlli di zona (uscite, raggiungibilita', contenuti mai caricati, limiti dei reset) e lint di stile di `pachimud validate`."""

from pathlib import Path
from typing import Any

import pytest

from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.content import validate_content
from pachimud.content.options import ValidateOptions
from pachimud.content.summary import format_summary


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Una zona con uscite a senso unico, una stanza isolata, porte storte, mob e oggetti mai caricati e testi fuori stile."""
    root = tmp_path_factory.mktemp("zonecheck")
    zone = root / "zones" / "zc"
    zone.mkdir(parents=True)
    (zone / "zone.yaml").write_text("zone_id: zc\nvnum: 7200\nname: zc\nbuilder: t\nbottom_vnum: 720000\ntop_vnum: 720099\n")
    desc = "|\n      " + "\n      ".join(["Una stanza abbastanza descritta,"] * 3)
    (zone / "rooms.yaml").write_text(
        f"""rooms:
  - vnum: 720000
    name: Ingresso
    description: {desc}
    exits:
      east: {{target_vnum: 720001, door_flag: CLOSABLE, keywords: porta}}
      north: {{target_vnum: 720002}}
  - vnum: 720001
    name: Stanza con porta
    description: {desc}
    exits:
      west: {{target_vnum: 720000}}
  - vnum: 720002
    name: Una nicchia a senso unico.
    description: Troppo corta, di notte piove.
  - vnum: 720003
    name: Stanza isolata
    description: {desc}
  - vnum: 720004
    name: Corridoio
    description: {desc}
    exits:
      east: {{target_vnum: 720005, door_flag: CLOSABLE, keywords: cancello}}
  - vnum: 720005
    name: Altro corridoio
    description: {desc}
    exits:
      west: {{target_vnum: 720004, door_flag: CLOSABLE, keywords: portone}}
      north: {{target_vnum: 720000, door_flag: CLOSABLE}}
"""
    )
    base = "thac0: 20, hp_dice: 1d8+1, damage_dice: 1d4+0, level: 5, armor_class: 5"
    (zone / "mobs.yaml").write_text(
        f"""mobs:
  - {{vnum: 720010, keywords: guardia, short_description: una guardia, long_description: Una guardia vigila qui., detailed_description: d, {base}}}
  - {{vnum: 720011, keywords: Orco Grosso, short_description: Una guardia., long_description: la guardia sta qui, detailed_description: d, {base}}}
  - {{vnum: 720012, keywords: fantasma, short_description: un fantasma, long_description: Un fantasma aleggia., detailed_description: d, {base}}}
"""
    )
    (zone / "objects.yaml").write_text(
        """objects:
  - {vnum: 720020, object_type: TRASH, keywords: sasso, short_description: un sasso, long_description: Un sasso giace a terra.}
  - {vnum: 720021, object_type: TRASH, keywords: mai, short_description: Un oggetto mai caricato da nessuno, long_description: cosa}
"""
    )
    (zone / "resets.yaml").write_text(
        """resets:
  mobs:
    - {mob_vnum: 720010, max_existing: 1, room_vnum: 720000, room_limit: 1}
    - {mob_vnum: 720010, max_existing: 1, room_vnum: 720001, room_limit: 1}
    - {mob_vnum: 720011, max_existing: 2, room_vnum: 720001, room_limit: 2}
  objects:
    - {obj_vnum: 720020, room_vnum: 720000, room_limit: 1}
"""
    )
    return root


def _issues(root: Path, strict: bool = False, **options: Any) -> dict[str, list[Any]]:
    report = validate_content([PACKAGED_DEFINITIONS, root], "en", inert=strict, options=options or None)
    found: dict[str, list[Any]] = {}
    for issue in report.issues:
        if issue.file and "zc" in issue.file or "720" in issue.message:
            found.setdefault(issue.code, []).append(issue)
    return found


def test_one_way_exits_and_unreachable_rooms(root: Path) -> None:
    found = _issues(root)
    one_way = found["exit-one-way"]
    assert [i.message.split(",")[0] for i in one_way] == ["stanza 720000", "stanza 720005"]  # 720002 e 720000 non tornano
    assert "720002" in one_way[0].message and "720000" in one_way[1].message and one_way[0].line
    assert [i.message.split(" ")[1] for i in found["room-unreachable"]] == ["720003", "720004", "720005"]  # 720004 e 720005 sono un'isola


def test_doors_must_agree_on_both_sides(root: Path) -> None:
    mismatches = _issues(root)["door-state-mismatch"]
    assert len(mismatches) == 2
    assert any("una porta ma la stanza 720001" in i.message for i in mismatches)
    assert any("cancello" in i.message and "portone" in i.message for i in mismatches)
    assert [i.message.split(",")[0] for i in _issues(root)["door-no-keywords"]] == ["stanza 720005"]


def test_content_that_nothing_loads(root: Path) -> None:
    found = _issues(root)
    assert [i.message.split(":")[0] for i in found["mob-never-loaded"]] == ["mob 720012"]
    assert [i.message.split(":")[0] for i in found["object-never-loaded"]] == ["oggetto 720021"]


def test_reset_max_existing_below_the_number_of_resets(root: Path) -> None:
    low = _issues(root)["reset-max-low"]
    assert [i.message.split(":")[0] for i in low] == ["mob 720010"] and "2 reset" in low[0].message


def test_cross_zone_exits_are_only_reported_when_strict(root: Path) -> None:
    assert "exit-target-out-of-zone" not in _issues(root)


def test_style_lint_of_rooms_mobs_and_objects(root: Path) -> None:
    found = _issues(root)
    assert "720002" in found["style-room-name"][0].message and "punto" in found["style-room-name"][0].message
    assert "720002" in found["style-room-description"][0].message and "720002" in found["style-time-word"][0].message
    assert any("notte" in i.message and "piove" in i.message for i in found["style-time-word"])
    shorts = " ".join(i.message for i in found["style-short"])
    assert "720011" in shorts and "720021" in shorts
    longs = [i.message for i in found["style-long"]]
    assert any("720011" in m and "maiuscolo" in m and "punto" in m for m in longs)
    assert any("720011" in i.message for i in found["style-mob-keywords"])


def test_the_options_turn_things_off_and_change_thresholds(root: Path) -> None:
    assert not any(code.startswith("style-") for code in _issues(root, style={"enabled": False}))
    found = _issues(root, ignore=["exit-one-way", "style-long"])
    assert "exit-one-way" not in found and "style-long" not in found and "room-unreachable" in found
    assert "style-room-description" not in _issues(root, style={"description_min_lines": 0, "description_max_lines": 50})
    assert ValidateOptions().style.short_max == 40


def test_a_clean_zone_has_no_new_warnings(tmp_path: Path) -> None:
    zone = tmp_path / "zones" / "ok"
    zone.mkdir(parents=True)
    (zone / "zone.yaml").write_text("zone_id: ok\nvnum: 7300\nname: ok\nbuilder: t\nbottom_vnum: 730000\ntop_vnum: 730099\n")
    desc = "|\n      " + "\n      ".join(["Una stanza abbastanza descritta,"] * 3)
    (zone / "rooms.yaml").write_text(
        f"rooms:\n  - vnum: 730000\n    name: Ingresso\n    description: {desc}\n    exits:\n      east: {{target_vnum: 730001}}\n"
        f"  - vnum: 730001\n    name: Uscita\n    description: {desc}\n    exits:\n      west: {{target_vnum: 730000}}\n"
    )
    report = validate_content([PACKAGED_DEFINITIONS, tmp_path], "en", inert=True)
    new = {"exit-one-way", "room-unreachable", "door-state-mismatch", "door-no-keywords", "mob-never-loaded", "object-never-loaded", "reset-max-low"}
    assert not [i for i in report.issues if i.code in new or i.code.startswith("style-")]
    assert "ok" in report.summary and "2 stanze" in format_summary(report.summary)


def test_the_config_carries_the_validate_section() -> None:
    from pachimud.config.schema.pachimud import PachimudConfig

    cfg = PachimudConfig.model_validate({"start_room": 1, "database_url": "sqlite:///x.db", "validate": {"ignore": ["exit-one-way"], "style": {"short_max": 30}}})
    assert cfg.content_validate == {"ignore": ["exit-one-way"], "style": {"short_max": 30}}
    assert ValidateOptions.model_validate(cfg.content_validate).style.short_max == 30
    assert PachimudConfig(start_room=1, database_url="sqlite:///x.db").content_validate == {}


def test_reset_max_low_counts_the_copies_of_count() -> None:
    """Una voce con `count: 3` conta come tre reset: `max_existing: 2` e' troppo basso."""
    from pathlib import Path
    from types import SimpleNamespace

    from pachimud.content.report import Report
    from pachimud.content.zonecheck import check_reset_limits

    def reset(count: int, cap: int) -> SimpleNamespace:
        return SimpleNamespace(resets=SimpleNamespace(mobs=[], objects=[SimpleNamespace(obj_vnum=7, max_existing=cap, count=count)]))

    low, fine = Report(), Report()
    check_reset_limits(low, [(reset(3, 2), Path("resets.yaml"))])
    check_reset_limits(fine, [(reset(3, 3), Path("resets.yaml"))])
    assert [i.code for i in low.issues] == ["reset-max-low"] and not fine.issues
