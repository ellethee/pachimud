"""Incantesimi e abilita' in YAML, e la pratica dal maestro di gilda."""

from fakes import NS

from pachimud.character.ability_tables import load_ability_tables
from pachimud.command.skills import how_good, practice_cmd, skills_cmd
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.skill.manager import SkillManager
from test_leveling import make


def setup(master_level: int = 30, classes=("mage",), race="human"):
    c, said = make(race, *classes)
    manager = SkillManager(NS(cfg=NS(definition_roots=[PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS])))
    manager.load_skills()
    master = NS(is_mob=True, level=master_level, teaches_class_ids=list(classes), name="il maestro")
    room = NS(characters_present=[master])
    c.srv = NS(ability_tables=load_ability_tables([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS]), skill_manager=manager, room=lambda vnum: room)
    c.current_room_vnum = 1
    c.practices = 3
    return c, said, manager


def test_stock_spells_and_skills_load_from_yaml() -> None:
    c, _, manager = setup()
    mm = manager.skills["magic_missile"]
    assert (mm.levels, mm.mana, mm.beats, mm.violent) == ({"mage": 1, "sorcerer": 1}, 15, 12, True)
    assert getattr(manager.find("magic"), "skill_id", None) == "magic_missile" and getattr(manager.find("pick lock"), "skill_id", None) == "pick_lock"
    assert manager.skills["armor"].levels["cleric"] == 2


def test_how_good_bands() -> None:
    assert [how_good(p) for p in (0, 10, 20, 40, 55, 70, 80, 85, 86)] == [
        "not_learned", "awful", "bad", "poor", "average", "fair", "good", "very_good", "superb"]


def test_practice_trains_with_the_guildmaster() -> None:
    c, said, _ = setup()
    c.intelligence = 13  # 20% a sessione
    practice_cmd(c, "magic", "missile")
    assert c.practices == 2 and c.skill_percentages["magic_missile"] == 20 and "magic_missile" in c.known_skill_ids
    assert said[-1] == "commands.skills.practice.player.train"
    for _ in range(2):
        practice_cmd(c, "magic missile")
    assert c.skill_percentages["magic_missile"] == 60 and c.practices == 0
    practice_cmd(c, "magic missile")
    assert said[-1] == "commands.skills.practice.errors.no_practices"
    c.practices = 1
    practice_cmd(c, "magic missile")
    assert said[-1] == "commands.skills.practice.errors.nothing_more"  # oltre il 60% si migliora solo usandola


def test_practice_refusals_and_listing() -> None:
    c, said, _ = setup(master_level=5)
    practice_cmd(c, "magic missile")
    assert said[-1] == "commands.skills.practice.errors.master_too_weak"  # 5 - 10 < 1
    practice_cmd(c, "armor")
    assert said[-1] == "commands.skills.practice.errors.too_weak"  # il mago di livello 1 non arriva al 5 richiesto
    practice_cmd(c, "nonsense")
    assert said[-1] == "commands.skills.practice.errors.unknown"
    thief, thief_said, _ = setup(classes=("thief",))
    practice_cmd(thief, "magic missile")
    assert thief_said[-1] == "commands.skills.practice.errors.unknown"  # un ladro non sa nulla degli incantesimi del mago


def test_practice_lists_what_the_master_teaches_and_skills_shows_known() -> None:
    c, said, _ = setup()
    practice_cmd(c)
    assert "commands.skills.practice.player.header" in said[0]
    assert any(line.startswith("[1] magic missile") for line in said)
    said.clear()
    c.skill_percentages.clear()  # la lingua della razza (lang_*) e' un'abilita' che si sa da subito
    skills_cmd(c)
    assert said == ["commands.skills.skills.errors.none"]
    c.skill_percentages["magic_missile"] = 30
    skills_cmd(c)
    assert said[-1].startswith("magic missile: 30%")


def test_translation_only_files_add_a_language_to_an_existing_skill(tmp_path) -> None:
    """`skills/sneak.fr.yaml` con solo `messages` aggiunge il francese senza ripetere la skill ne' perdere it/en."""
    mine = tmp_path / "skills"
    mine.mkdir()
    (mine / "sneak.fr.yaml").write_text(
        "messages:\n  player.try: \"Ok, tu vas essayer de te déplacer en silence.\"\n  refuso: \"x\"\n", encoding="utf-8"
    )
    (mine / "nessuna.fr.yaml").write_text("messages:\n  a: b\n", encoding="utf-8")  # skill inesistente: solo un avviso
    manager = SkillManager(NS(cfg=NS(definition_roots=[PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, tmp_path])))
    manager.load_skills()
    sneak = manager.skills["sneak"]
    assert str(sneak.message("player.try", "fr")).startswith("Ok, tu vas")
    assert str(sneak.message("player.try", "it")).startswith("Ok, proverai") and str(sneak.message("player.try", "en")).startswith("Ok, you'll")
    assert sneak.message("player.try", "de") == sneak.message("player.try", "en")  # lingua senza testo: quella predefinita
    assert sneak.levels["thief"] == 7 and "nessuna" not in manager.skills


def test_il_maestro_di_lore_insegna_le_consider_a_chiunque() -> None:
    thief, said, _ = setup(classes=("thief",))
    thief.intelligence = 13
    practice_cmd(thief, "consider animal")
    assert said[-1] == "commands.skills.practice.errors.unknown"  # nessun maestro di lore qui
    lore_master = NS(is_mob=True, level=20, teaches_class_ids=None, teaches_skill_ids=["consider_animal", "read_magic"], name="il maestro di lore")
    thief.srv.room(1).characters_present.append(lore_master)
    practice_cmd(thief, "consider animal")
    assert said[-1] == "commands.skills.practice.player.train" and thief.skill_percentages["consider_animal"] == 20
    practice_cmd(thief, "consider demon")
    assert said[-1] == "commands.skills.practice.errors.unknown"  # questa non la insegna lui
    practice_cmd(thief)
    assert any(line.startswith("[lore] consider animal") for line in said)
