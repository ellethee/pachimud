"""Classe Necromante: definizione, razze e livelli degli incantesimi.

La classe vive nell'estensione `pachimud.extras.necromancer` e porta da sola le razze (`races`, `race_choices`) e i livelli delle magie di serie (`skills`)."""

from pathlib import Path
from fakes import NS
from typing import Any

import yaml

from pachimud.character.classes.base_class import BaseClass
from pachimud.character.classes.manager import ClassManager
from pachimud.character.race.manager import RaceManager
from pachimud.character.race.schema.loader_race import class_limit
from pachimud.config.paths import PACKAGED_DEFINITIONS as CORE
from pachimud.packs.classic import definitions_path as CLASSIC
from pachimud.skill.manager import SkillManager

EXT = CORE.parent / "extras" / "necromancer" / "definitions"


def _cfg(*roots: Path) -> Any:
    """La parte di configurazione che i gestori leggono."""
    return NS(cfg=NS(definition_roots=list(roots), start_room=3001, default_language="it"))


def test_necromancer_class_follows_the_manual() -> None:
    """Indice 11, 50 livelli mortali con i titoli dell'appendice C e la tabella esperienza del Necromante."""
    c = BaseClass.load_from_yaml(EXT / "classes" / "necromancer.yaml")
    assert c.index == 11 and c.titles[1].male == "Aspirante" and c.titles[50].male == "Dominatore degli inferi"
    assert c.exp_per_level[50] == 70_000_000 and len(c.titles) == 61


def test_equivalence_races_with_the_extension_on() -> None:
    """Con l'estensione accesa i livelli massimi e le scelte di classe sono quelli di prima dello spostamento."""
    on = RaceManager(_cfg(CORE, *CLASSIC, EXT))
    on.load_races()
    limits = {rid: class_limit(r.class_max_level, "necromancer") for rid, r in on.races.items() if r.class_max_level}
    assert {k: v for k, v in limits.items() if v} == {"human": 50, "drow": 50, "dark_dwarf": 50, "half_elf": 45}
    assert all(len(r.class_max_level) == 11 for r in on.races.values() if r.class_max_level and not r.mob_only)
    assert on.races["human"].class_choices[-1] == ["necromancer"] and len(on.races["human"].class_choices) == 16
    assert on.races["half_elf"].class_choices[-2:] == [["warrior", "necromancer"], ["thief", "necromancer"]]
    assert on.races["drow"].class_choices[-4:] == [["necromancer"], ["warrior", "necromancer"], ["thief", "necromancer"], ["warrior", "thief", "necromancer"]]
    assert ["necromancer"] not in on.races["elf"].class_choices


def test_the_extension_off_the_class_and_its_slices_are_gone() -> None:
    """Spenta, nessuna razza nomina il Necromante e nessuna magia lo cita."""
    off = RaceManager(_cfg(CORE, *CLASSIC))
    off.load_races()
    assert all("necromancer" not in r.class_max_level and not any("necromancer" in c for c in r.class_choices) for r in off.races.values())
    classes = ClassManager(_cfg(CORE, *CLASSIC))
    classes.load_classes()
    assert "necromancer" not in classes.classes
    skills = SkillManager(_cfg(CORE, *CLASSIC))
    skills.load_skills()
    assert all("necromancer" not in s.levels for s in skills.skills.values())


def test_manual_spell_levels_are_assigned() -> None:
    """`anima corpo` 1, `scudo di ossa` 4, `nube mefitica` 24 (11.5.11), come prima, anche per le magie di serie."""
    skills = SkillManager(_cfg(CORE, *CLASSIC, EXT))
    skills.load_skills()
    levels = {sid: s.levels["necromancer"] for sid, s in skills.skills.items() if "necromancer" in s.levels}
    assert len(levels) == 32  # 21 di serie, 5 solo sue e le 6 delle anime
    assert (levels["animate_dead"], levels["bone_shield"], levels["foul_cloud"], levels["cold_missile"], levels["faerie_fire"]) == (1, 4, 24, 1, 5)
    assert skills.skills["animate_dead"].levels["mage"] == 16  # le altre classi restano


def test_race_or_skill_value_wins_over_the_class_slice(tmp_path: Path) -> None:
    """Se la razza o la skill scrive gia' la classe, la fetta della classe non la sovrascrive."""
    (tmp_path / "races").mkdir()
    (tmp_path / "races" / "human.yaml").write_text(yaml.safe_dump({"race_id": "human", "extends": "human", "class_max_level": {"necromancer": 7}}))
    (tmp_path / "skills").mkdir()
    (tmp_path / "skills" / "sleep.yaml").write_text(yaml.safe_dump({"skill_id": "sleep", "extends": "sleep", "levels": {"necromancer": 33}}))
    races = RaceManager(_cfg(CORE, *CLASSIC, EXT, tmp_path))
    races.load_races()
    assert races.races["human"].class_max_level["necromancer"] == 7 and races.races["drow"].class_max_level["necromancer"] == 50
    skills = SkillManager(_cfg(CORE, *CLASSIC, EXT, tmp_path))
    skills.load_skills()
    assert skills.skills["sleep"].levels["necromancer"] == 33 and skills.skills["slow"].levels["necromancer"] == 7


def test_validate_reports_unknown_races_and_skills_of_a_class_slice(tmp_path: Path) -> None:
    """`races`, `race_choices` e `skills` di una classe che nominano razze o skill inesistenti sono avvisi con file e riga."""
    from pachimud.content.validate import validate_content

    (tmp_path / "classes").mkdir()
    (tmp_path / "classes" / "bardo.yaml").write_text(yaml.safe_dump({
        "class_id": "bardo", "extends": "warrior", "index": 12, "name": "Bardo", "abbreviation": "Br",
        "races": {"human": 51, "nonesiste": 10}, "race_choices": {"orco_fantasma": [["bardo"]]}, "skills": {"sleep": 3, "magia_fantasma": 2}}))
    codes = [(i.code, i.message) for i in validate_content([CORE, *CLASSIC, tmp_path], "en", []).warnings]
    assert sum(c == "race-not-defined" for c, _ in codes) == 2 and any("magia_fantasma" in m for c, m in codes if c == "skill-not-defined")
