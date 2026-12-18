"""Esperienza e livelli."""

from fakes import NS

from pachimud.character.ability_tables import load_ability_tables
from pachimud.character.character import Character
from pachimud.character.classes.base_class import BaseClass
from pachimud.character.enums import Sex
from pachimud.character.leveling import advance_level, gain_exp, gain_level, race_max
from pachimud.character.race.base_race import BaseRace
from pachimud.character.race.schema.loader_race import LoaderRace
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS

DEFS = PACKAGED_DEFINITIONS


def make(race_id: str, *class_ids: str) -> tuple[Character, list[str]]:
    said: list[str] = []
    player = NS(t=lambda key, **kw: key, send_message=said.append, tell=lambda *lines: said.extend(lines))
    classes = [BaseClass.load_from_yaml(DEFS / "classes" / f"{c}.yaml") for c in class_ids]
    data = load_yaml(DEFS / "races" / f"{race_id}.yaml", dict)
    overlay = CLASSIC_DEFINITIONS / "races" / f"{race_id}.yaml"  # le competenze di partenza (`class_skills`) stanno nel pacchetto
    if overlay.exists():
        data.update({k: v for k, v in load_yaml(overlay, dict).items() if k != "extends"})
    race = BaseRace.from_loader(LoaderRace.model_validate(data))
    c = Character.create("Bo", NS(id=1), race, classes, Sex.MALE, player)
    c.srv = NS(ability_tables=load_ability_tables([DEFS]))
    return c, said


def test_new_character_starts_at_first_level() -> None:
    c, _ = make("half_elf", "thief")
    assert c.gold == 150 and c.experience == 1 and c.speaks == "common"
    assert c.title == "the Half-Elf Delinquent" and c.skill_percentages == {"lang_common": 95, "hide": 5, "steal": 10}
    drow, _ = make("drow", "thief", "warrior")
    assert drow.speaks == "elvish" and drow.skill_percentages["sneak"] == 20
    giant, _ = make("half_giant", "warrior")
    assert giant.skill_percentages == {"lang_giantish": 95} and 300 <= giant.height <= 400 and 300 <= giant.weight <= 900


def test_gain_exp_is_split_doubled_at_level_one_and_capped_by_the_guild() -> None:
    c, said = make("human", "warrior")
    gain_exp(c, 100)
    assert c.experience == 1 + 200  # livello 1: raddoppia
    two, _ = make("human", "warrior", "thief")
    gain_exp(two, 100)
    assert two.experience == 1 + 100  # diviso per due classi, poi raddoppiato
    c.experience = 999
    gain_exp(c, 10000)  # supera il livello 2 e oltre: si ferma un punto prima del livello 3
    assert c.experience == 2500 - 1 and "leveling.go_to_guild" in said


def test_advance_level_in_the_guild(monkeypatch) -> None:
    monkeypatch.setattr("pachimud.character.leveling.random.randint", lambda a, b: b)
    c, said = make("human", "warrior")
    hp, practices = c.hit_points_max, c.practices
    assert not gain_level(c, "warrior") and said[-1] == "leveling.not_enough_exp"
    c.experience = 2000
    assert gain_level(c, "warrior") and c.levels == {"warrior": 2} and c.level == 2
    assert c.hit_points_max > hp and c.practices > practices and c.title.startswith("the Human ")
    assert said[-1] == "leveling.raise_level"


def test_racial_max_stops_the_advance() -> None:
    c, said = make("dwarf", "thief")
    assert race_max(c, "thief") == 35 and race_max(c, "mage") == 0
    c.set_class_level("thief", 35)
    c.experience = 10**9
    assert not gain_level(c, "thief") and said[-1] == "leveling.cannot_advance"


def test_hit_points_per_level_are_split_between_classes(monkeypatch) -> None:
    monkeypatch.setattr("pachimud.character.leveling.random.randint", lambda a, b: b)
    c, _ = make("human", "warrior", "thief")
    c.constitution = 18
    hp = c.hit_points_max
    c.experience = 10**6
    assert advance_level(c, "warrior")  # d16 + 4 (COS 18, guerriero senza tetto) = 20, diviso per due classi
    assert c.hit_points_max == hp + 10


def test_la_morte_toglie_l_esperienza_in_percentuale_per_fascia_e_rinasce() -> None:
    """Hole 0/10/15/20/25/30% e 10% a 50; fino al livello 20 si rinasce a meta' dei massimali, oltre con 1 PF."""
    from pachimud.character.progression import band_value, load_progression

    table = load_progression([DEFS])
    levels = (1, 5, 6, 10, 11, 20, 21, 30, 31, 40, 41, 49, 50)
    assert [band_value(table.death_hole, lv) for lv in levels] == [0, 0, 10, 10, 15, 15, 20, 20, 25, 25, 30, 30, 10]
    for level, exp_after, hp in ((5, 1000, 50), (30, 800, 1), (50, 900, 1)):
        c, _ = make("human", "warrior")
        c.set_class_level("warrior", level)
        c.srv = None  # type: ignore[assignment]  # senza server: stanza vuota e tabelle di serie
        c.experience, c.hit_points_max, c.mana_max, c.mana_current, c.move_max, c.move_current = 1000, 100, 100, 10, 100, 80
        c.die()
        assert (c.experience, c.hit_points_current) == (exp_after, hp), level
        assert (c.mana_current, c.move_current) == ((50, 80) if level <= 20 else (10, 80))
