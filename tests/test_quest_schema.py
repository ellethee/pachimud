"""Schema YAML delle quest e controlli di `pachimud validate` (`docs/quest.md`)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.content import validate_content
from pachimud.quest.schema import LoaderQuest, LoaderQuestsFile


def _quest(**kw: object) -> dict:
    return {"id": "q1", "name": "Q", "objectives": [{"id": "o", "type": "kill", "mob": 1}], **kw}


def test_objective_fields_depend_on_type() -> None:
    assert LoaderQuest.model_validate(_quest()).objectives[0].count == 1
    for obj in ({"id": "o", "type": "kill"}, {"id": "o", "type": "deliver", "mob": 1}, {"id": "o", "type": "visit", "room": 1, "count": 2},
                {"id": "o", "type": "kill", "mob": 1, "consume": True}):
        with pytest.raises(ValidationError):
            LoaderQuest.model_validate(_quest(objectives=[obj]))
    with pytest.raises(ValidationError):
        LoaderQuest.model_validate(_quest(objectives=[{"id": "o", "type": "visit", "room": 1}, {"id": "o", "type": "visit", "room": 2}]))
    with pytest.raises(ValidationError):
        LoaderQuest.model_validate(_quest(id="due parole"))


def test_mission_giver_needs_targets_and_sane_ranges() -> None:
    base = {"mob": 1, "time_limit_minutes": 30, "points_min": 1, "points_max": 5, "mob_targets": [2]}
    assert LoaderQuestsFile.model_validate({"mission_givers": [base]}).mission_givers[0].min_level == 6
    for bad in ({**base, "mob_targets": []}, {**base, "points_min": 9}):
        with pytest.raises(ValidationError):
            LoaderQuestsFile.model_validate({"mission_givers": [bad]})


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """Una zona con una stanza, un mob, un oggetto e un file di quest con tutti gli errori di riferimento."""
    zone = tmp_path / "zones" / "qz"
    zone.mkdir(parents=True)
    (zone / "zone.yaml").write_text("zone_id: qz\nvnum: 7300\nname: qz\nbuilder: t\nbottom_vnum: 730000\ntop_vnum: 730099\n")
    (zone / "rooms.yaml").write_text("rooms:\n  - vnum: 730000\n    name: Stanza\n    description: Una stanza.\n")
    (zone / "mobs.yaml").write_text("mobs:\n  - vnum: 730001\n    keywords: topo\n    short_description: un topo\n    long_description: Un topo.\n"
                                    "    detailed_description: Un topo.\n    level: 1\n    thac0: 20\n    armor_class: 10\n    hp_dice: 1d4+1\n    damage_dice: 1d2+0\n")
    (zone / "objects.yaml").write_text("objects:\n  - vnum: 730002\n    keywords: coda\n    short_description: una coda\n    long_description: Una coda.\n    object_type: TRASH\n")
    return tmp_path


def _codes(root: Path) -> set[str]:
    return {i.code for i in validate_content([PACKAGED_DEFINITIONS, root]).issues}


def test_validate_quest_references(root: Path) -> None:
    (root / "zones" / "qz" / "quest.yaml").write_text(
        """quests:
  - id: a
    name: A
    requires: {quests: [zzz, a], classes: [nonesiste]}
    objectives:
      - {id: k, type: kill, mob: 999999}
      - {id: b, type: bring, object: 999998}
      - {id: v, type: visit, room: 999997}
    rewards: {objects: [999996]}
  - id: a
    name: Doppia
    objectives: [{id: k, type: kill, mob: 730001}]
mission_givers:
  - {mob: 999995, time_limit_minutes: 5, points_min: 1, points_max: 2, mob_targets: [999994], object_targets: [999993],
     rewards: [{id: r, name: R, object: 999992, price: 5}]}
"""
    )
    codes = {i.code for i in validate_content([PACKAGED_DEFINITIONS, root]).issues}
    assert {"quest-duplicate", "quest-mob-missing", "quest-object-missing", "quest-room-missing", "quest-requires-missing", "quest-cycle", "class-unknown"} <= codes


def test_validate_good_quest_is_clean(root: Path) -> None:
    (root / "zones" / "qz" / "quests.yaml").write_text(
        "quests:\n  - id: a\n    name: A\n    objectives: [{id: k, type: kill, mob: 730001}, {id: b, type: bring, object: 730002}]\n"
        "    rewards: {gold: 5, objects: [730002]}\n"
    )
    report = validate_content([PACKAGED_DEFINITIONS, root])
    assert not [i for i in report.issues if "quest" in i.code or "quest" in (i.file or "") and i.level == "error"]
    assert report.index.quests == {"a": str(root / "zones" / "qz" / "quests.yaml")}
