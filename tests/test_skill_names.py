"""Nomi italiani delle magie (`messages.name`) e `item_types` (in quali oggetti sta una magia)."""

from pathlib import Path
from fakes import NS

import pytest

from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.content import validate_content
from pachimud.skill.casting import find_spell
from pachimud.skill.manager import SkillManager


@pytest.fixture(scope="module")
def manager() -> SkillManager:
    """Le skill di serie."""
    m = SkillManager(NS(cfg=NS(definition_roots=[PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS])))
    m.load_skills()
    return m


def test_the_title_is_localized_with_a_fallback_to_the_name(manager: SkillManager) -> None:
    armor = manager.skills["armor"]
    assert (armor.title("it"), armor.title("en"), armor.title(None), armor.title("fr")) == ("Armatura", "armor", "armor", "armor")
    assert manager.skills["backstab"].title("it") == manager.skills["backstab"].name  # una abilita' senza nome italiano


def test_a_spell_is_found_by_its_english_or_italian_name(manager: SkillManager) -> None:
    assert manager.find("armor").skill_id == "armor" and manager.find("armatura").skill_id == "armor"  # type: ignore[union-attr]
    assert find_spell(manager, ("mani", "brucianti", "orco"))[0].skill_id == "burning_hands"  # type: ignore[union-attr]
    assert find_spell(manager, ("burning", "hands", "orco")) == (manager.skills["burning_hands"], ("orco",))


def test_the_english_name_wins_over_an_italian_one_with_the_same_prefix(manager: SkillManager) -> None:
    for text in ("cure", "mag", "sleep", "fire"):
        english = next((s for s in manager.skills.values() if s.name.lower().startswith(text)), None)
        assert english is None or manager.find(text) is english


def test_item_types_of_spells(manager: SkillManager) -> None:
    assert manager.skills["armor"].item_types == ["potion", "scroll", "wand", "ointment"]
    assert manager.skills["burning_hands"].item_types == ["scroll", "wand", "staff"]
    assert manager.skills["backstab"].item_types is None  # un'abilita': nessun vincolo


def _validate(tmp_path: Path, spells: str, extra_skill: str = ""):
    zone = tmp_path / "zones" / "zi"
    zone.mkdir(parents=True)
    (zone / "zone.yaml").write_text("zone_id: zi\nvnum: 7200\nname: zi\nbuilder: t\nbottom_vnum: 720000\ntop_vnum: 720099\n")
    (zone / "rooms.yaml").write_text("rooms:\n  - {vnum: 720000, name: a, description: d}\n")
    (zone / "objects.yaml").write_text(
        "objects:\n"
        f"  - {{vnum: 720001, object_type: POTION, keywords: p, short_description: p, long_description: p, spells: {spells}}}\n"
        "  - {vnum: 720002, object_type: WAND, keywords: w, short_description: w, long_description: w, spell: burning hands}\n"
    )
    if extra_skill:
        (tmp_path / "skills").mkdir()
        (tmp_path / "skills" / "nope.yaml").write_text(extra_skill)
    return validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, tmp_path], "en")


def test_validate_warns_about_a_spell_not_allowed_in_that_object(tmp_path: Path) -> None:
    report = _validate(tmp_path, "[burning hands]")  # `burning hands` non e' ammessa in pozione, si' in bacchetta
    bad = [i for i in report.warnings if i.code == "item-spell-not-allowed"]
    assert len(bad) == 1 and "720001" in bad[0].message and "POTION" in bad[0].message and str(bad[0].file).endswith("objects.yaml")


def test_validate_accepts_allowed_spells_and_skills_without_item_types(tmp_path: Path) -> None:
    report = _validate(tmp_path, "[armor, nope]", "skill_id: nope\nname: nope\nkind: spell\n")
    assert not [i for i in report.issues if i.code == "item-spell-not-allowed" and "720001" in i.message]


def test_an_empty_item_types_allows_it_nowhere(tmp_path: Path) -> None:
    report = _validate(tmp_path, "[nope]", "skill_id: nope\nname: nope\nkind: spell\nitem_types: []\n")
    assert [i for i in report.warnings if i.code == "item-spell-not-allowed" and "nessuno" in i.message]
