"""Creazione del personaggio: punteggi, punti ferita, mana, movimento, razze e classi."""

from fakes import NS, stock_class_files, stock_race_data

import pytest

from pachimud.character.character import Character
from pachimud.character.classes.base_class import BaseClass
from pachimud.character.creation import (
    ATTRIBUTES,
    assign_stats,
    class_allowed,
    class_columns,
    class_options,
    mana_limit,
    move_limit,
    parse_priority,
    short_names,
    start_hit_points,
)
from pachimud.character.enums import Sex
from pachimud.character.race.base_race import BaseRace
from pachimud.character.race.schema.loader_race import LoaderRace
from pachimud.common.helpers.stats_helper import generate_stats
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS

DEFS = PACKAGED_DEFINITIONS


def cls(name: str) -> BaseClass:
    return BaseClass.load_from_yaml(stock_class_files()[name])


def race(name: str) -> BaseRace:
    return BaseRace.from_loader(LoaderRace.model_validate(stock_race_data(name)))


def test_generate_stats_is_sorted_and_averages_at_least_nine() -> None:
    for _ in range(200):
        stats = generate_stats()
        assert stats == sorted(stats, reverse=True) and len(stats) == 6 and sum(stats) / 6 >= 9.0


def test_assign_stats_follows_priority_and_race_modifiers() -> None:
    rolls = [18, 16, 14, 12, 10, 8]
    stats = assign_stats(rolls, ["strength", "wisdom", "dexterity", "constitution", "intelligence", "charisma"], race("elf"))
    assert stats["strength"] == 18 and stats["wisdom"] == 16 and stats["charisma"] == 8
    assert stats["dexterity"] == 15 and stats["constitution"] == 11  # elfo: DES +1, COS -1
    with pytest.raises(ValueError):
        assign_stats(rolls, ["strength"] * 6, race("human"))


def test_parse_priority_accepts_english_and_italian_letters() -> None:
    expected = ["strength", "intelligence", "wisdom", "dexterity", "constitution", "charisma"]
    assert parse_priority("str int wis dex con cha") == expected
    assert parse_priority("F I S A CO CA") == expected  # iniziali italiane
    assert parse_priority("str int wis dex con") is None and parse_priority("str str wis dex con cha") is None
    assert parse_priority("xx int wis dex con cha") is None
    assert parse_priority(short_names(expected)) == expected


def test_classes_allowed_by_race_like_racialmax() -> None:
    assert class_allowed(race("human"), "paladin") and not class_allowed(race("dwarf"), "mage")
    assert class_allowed(race("dwarf"), "cleric") and not class_allowed(race("elf"), "barbarian")


def test_start_hit_points_mana_and_move(monkeypatch) -> None:
    monkeypatch.setattr("pachimud.character.creation.random.randint", lambda a, b: b)
    assert start_hit_points([cls("mage")], race("human")) == 10 + 4
    assert start_hit_points([cls("barbarian")], race("human")) == 10 + 10 + 10  # d10 + 10 del barbaro
    classes = {"mage": cls("mage"), "cleric": cls("cleric"), "barbarian": cls("barbarian")}
    assert mana_limit({"mage": 1}, classes, 13) == 100 + 5 + ((13 // 3) + 2) * 3
    assert mana_limit({"cleric": 3}, classes, 13) == 100 + 5 + 18  # livello // 3
    assert mana_limit({"barbarian": 5}, classes, 18) == 100  # barbaro puro
    assert mana_limit({"mage": 1, "cleric": 3}, classes, 13) == (105 + 105) // 2 + 18
    assert move_limit(13, race("human"), [cls("mage")]) == 113
    assert move_limit(13, race("dwarf"), [cls("mage")]) == 78 and move_limit(13, race("elf"), [cls("mage")]) == 133
    assert move_limit(13, race("human"), [cls("barbarian")]) == 158


@pytest.mark.parametrize("name", ["warrior", "ranger", "mage"])
def test_create_builds_a_complete_character(name) -> None:
    c = Character.create(
        "Bo", NS(id=1), race("human"), [cls(name)], Sex.MALE, NS(), attrs_priority=list(ATTRIBUTES)
    )
    assert c.strength >= c.intelligence >= c.wisdom >= c.dexterity >= c.constitution >= c.charisma
    assert c.hit_points_max == c.hit_points_current >= 11
    assert c.mana_max >= 100 and c.move_max == 100 + c.constitution
    assert c.alignment == (1000 if name == "ranger" else 0)


def test_multiclass_choices_come_from_the_race_table() -> None:
    classes = {c.class_id: c for c in (cls(n) for n in ("mage", "cleric", "warrior", "thief", "druid", "monk", "barbarian", "paladin", "ranger"))}
    human = [[c.class_id for c in combo] for combo in class_options(race("human"), classes)]
    assert ["warrior", "cleric", "mage"] in human and ["thief", "cleric", "mage"] in human and len(human) == 15
    assert [[c.class_id for c in combo] for combo in class_options(race("half_giant"), classes)] == [["warrior"], ["barbarian"]]
    assert ["mage", "warrior"] not in [[c.class_id for c in o] for o in class_options(race("dwarf"), classes)]


def test_start_hit_points_of_a_multiclass_character(monkeypatch) -> None:
    monkeypatch.setattr("pachimud.character.creation.random.randint", lambda a, b: b)
    mage, warrior, thief = cls("mage"), cls("warrior"), cls("thief")
    # 10 * 3 + d4 + d10 + d6, diviso per 3
    assert start_hit_points([warrior, mage, thief], race("human")) == (30 + 4 + 10 + 6) // 3
    assert start_hit_points([cls("warrior"), cls("paladin")], race("human")) == (20 + 10) // 2  # stesso gruppo: un solo d10
    assert start_hit_points([cls("warrior")], race("half_giant")) == 10 + 15 + 10


def test_create_a_multiclass_half_race_character() -> None:
    c = Character.create("Bo", NS(id=1), race("half_elf"), [cls("warrior"), cls("thief")], Sex.FEMALE, NS())
    assert c.class_levels == {"warrior": 1, "thief": 1} and c.class_id == "warrior"
    assert c.mana_max == (100 + 100) // 2 + ((c.intelligence // 3) + 2) * 3 and c.move_max == 100 + c.constitution + 20


def test_all_playable_races_are_defined() -> None:
    names = ("dwarf", "elf", "gold_elf", "wild_elf", "human", "gnome", "halfling", "half_elf", "half_orc", "half_ogre", "half_giant", "drow")
    for name in names:
        r = race(name)
        assert not r.mob_only and len(r.class_max_level) == 10 and r.class_choices, name
        for combo in r.class_choices:
            assert all(r.class_max_level[cid] > 0 for cid in combo), (name, combo)  # nessuna classe a 0 nelle scelte


def test_race_limits_table_like_show_race_choice() -> None:
    from pachimud.character.creation import race_limits_table

    rows = race_limits_table(
        [("Dwarf", race("dwarf")), ("Human", race("human"))],
        class_columns({c: cls(c) for c in ("mage", "cleric", "warrior", "thief", "druid", "monk", "barbarian", "sorcerer", "paladin", "ranger")}),
    )
    assert rows[0].split()[:3] == ["#", "mu", "cl"]
    assert rows[1].split()[2:] == ["Dwarf", "0", "51", "51", "35", "0", "0", "0", "0", "45", "30"]  # massimi di classe del nano
    assert rows[2].split()[3:] == ["51"] * 10


def test_prestige_races_have_their_roll_tables_and_classes() -> None:
    """Razze di prestigio: tabella di rollaggio e classi ammesse."""
    snake, dark, hdwarf, hgnome = (race(n) for n in ("snake_man", "dark_dwarf", "half_dwarf", "half_gnome"))
    assert (snake.stats.dexterity, snake.max_stats.strength, snake.points) == (10, 15, 12)
    assert (dark.stats.constitution, dark.max_stats.constitution, dark.points) == (12, 17, 16)
    assert (hdwarf.stats.intelligence, hdwarf.max_stats.dexterity, hdwarf.points) == (8, 15, 17)
    assert (hgnome.stats.charisma, hgnome.max_stats.charisma, hgnome.points) == (7, 12, 15)
    for r in (snake, dark, hdwarf, hgnome):
        assert not r.mob_only and len(r.class_max_level) == 10 and r.class_choices
        for combo in r.class_choices:
            assert all(r.class_max_level[cid] > 0 for cid in combo)
    assert ["mage", "warrior"] in snake.class_choices and snake.class_max_level["mage"] == 50
    assert ["warrior"] not in dark.class_choices
    assert ["cleric", "thief"] in race("dwarf").class_choices and race("half_elf").class_max_level["cleric"] == 35  # i tetti di razza restano


def test_extra_languages_are_defined_as_skills() -> None:
    """Le sei lingue in piu' hanno la loro abilita' `lang_*` e l'uomo serpente parla il Rettiloide."""
    from pachimud.config.balance import balance

    languages = balance.character.languages

    for name in ("necromantic", "draconic", "reptilian", "planar", "ancient", "mixed"):
        assert name in languages and (CLASSIC_DEFINITIONS / "skills" / f"lang_{name}.yaml").exists(), name
    assert race("snake_man").default_language == "reptilian"
    assert all((CLASSIC_DEFINITIONS / "skills" / f"lang_{name}.yaml").exists() for name in languages)


def test_wildcard_class_limit_covers_unlisted_classes() -> None:
    """`"*"` in `class_max_level` vale per le classi non elencate; senza jolly una classe che manca vale 0, senza tabella 51."""
    from pachimud.character.race.schema.loader_race import class_limit

    assert class_limit({"warrior": 51, "*": 30}, "bardo") == 30 and class_limit({"warrior": 51, "*": 30}, "warrior") == 51
    assert class_limit({"warrior": 51}, "bardo") == 0 and class_limit({"*": 0, "mage": 5}, "bardo") == 0 and class_limit({}, "bardo") == 51


def test_new_character_starts_with_practice_sessions() -> None:
    """Al primo livello ogni classe fa un `advance_level` e da' sessioni di pratica; senza, un nuovo personaggio non pratica nulla."""
    one = Character.create("Bo", NS(id=1), race("human"), [cls("mage")], Sex.MALE, NS())
    assert one.practices == 2
    three = Character.create("Bo", NS(id=1), race("half_elf"), [cls("warrior"), cls("thief"), cls("cleric")], Sex.FEMALE, NS())
    assert three.practices == 3
