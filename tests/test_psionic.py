"""Estensione `pachimud.extras.psionic`: la classe Psionico porta da sola razze e livelli delle abilita' di serie; spenta, niente."""

from pathlib import Path
from typing import Any

from fakes import NS

from pachimud.character.classes.base_class import BaseClass
from pachimud.character.classes.manager import ClassManager
from pachimud.character.race.manager import RaceManager
from pachimud.character.race.schema.loader_race import class_limit
from pachimud.config import tables
from pachimud.config.paths import PACKAGED_DEFINITIONS as CORE
from pachimud.packs.classic import definitions_path as CLASSIC
from pachimud.extras.psionic.balance import balance
from pachimud.skill.manager import SkillManager

EXT = CORE.parent / "extras" / "psionic" / "definitions"
LIMITS = {"dark_dwarf": 50, "drow": 40, "elf": 40, "gnome": 50, "gold_elf": 40, "half_elf": 40, "half_gnome": 50, "human": 51, "wild_elf": 40}
"""Il livello massimo da psionico per razza, com'era scritto nei file di razza prima dello spostamento (le altre razze con una tabella: 0)."""
CHOICES = {"dark_dwarf": [["psi"], ["warrior", "psi"]], "drow": [["psi"], ["thief", "psi"]], "elf": [["psi"], ["warrior", "psi"], ["thief", "psi"]],
           "gnome": [["thief", "psi"]], "gold_elf": [["psi"]], "half_elf": [["psi"], ["warrior", "psi"]], "wild_elf": [["psi"]], "human": [["psi"]],
           "half_gnome": [["psi"], ["warrior", "psi"], ["thief", "psi"]]}
"""Le combinazioni con `psi` per razza, com'erano prima dello spostamento."""


def _cfg(*roots: Path) -> Any:
    """La parte di configurazione che i gestori leggono."""
    return NS(cfg=NS(definition_roots=list(roots), start_room=3001, default_language="it"))


def test_con_l_estensione_accesa_razze_e_scelte_sono_quelle_di_prima() -> None:
    """Livelli massimi e combinazioni di classi di ogni razza, come prima dello spostamento (le scelte stanno in coda a quelle di serie)."""
    on = RaceManager(_cfg(CORE, *CLASSIC, EXT))
    on.load_races()
    limits = {rid: class_limit(r.class_max_level, "psi") for rid, r in on.races.items() if r.class_max_level}
    assert {k: v for k, v in limits.items() if v} == LIMITS
    assert all(len(r.class_max_level) == 11 for r in on.races.values() if r.class_max_level and not r.mob_only)
    for rid, race in on.races.items():
        assert [c for c in race.class_choices if "psi" in c] == CHOICES.get(rid, []), rid


def test_spenta_nessuna_razza_ne_classe_ne_abilita_la_nomina() -> None:
    """Senza l'estensione la classe non esiste, nessuna razza la nomina e nessuna abilita' di serie ha un livello da psionico."""
    off = RaceManager(_cfg(CORE, *CLASSIC))
    off.load_races()
    assert all("psi" not in r.class_max_level and not any("psi" in c for c in r.class_choices) for r in off.races.values())
    classes = ClassManager(_cfg(CORE, *CLASSIC))
    classes.load_classes()
    assert "psi" not in classes.classes
    skills = SkillManager(_cfg(CORE, *CLASSIC))
    skills.load_skills()
    assert all("psi" not in s.levels for s in skills.skills.values())


def test_la_classe_e_le_sue_abilita() -> None:
    """Indice 10, capacita' `psionic`; i 33 poteri e abilita' sono solo suoi, le tre abilita' di tutti hanno il suo livello 1."""
    psi = BaseClass.load_from_yaml(EXT / "classes" / "psi.yaml")
    assert psi.index == 10 and "psionic" in psi.abilities and psi.mana is not None and psi.mana.base == 100
    on = SkillManager(_cfg(CORE, *CLASSIC, EXT))
    on.load_skills()
    own = sorted(p.stem for p in (EXT / "skills").glob("*.yaml"))
    assert len(own) == 33 and all(on.skills[s].levels.keys() == {"psi"} for s in own)
    assert [on.skills[s].levels["psi"] for s in ("swim", "sign", "language_lore")] == [1, 1, 1]


def test_il_dado_di_forza_viene_dalla_tabella_dell_estensione() -> None:
    """`psi strength`: vale il dado piu' grande fra le classi di chi lancia (guerriero 8, chierico e ladro 6, le altre 4)."""
    assert balance.die_for(["warrior"]) == 8 and balance.die_for(["cleric", "thief"]) == 6 and balance.die_for(["mage", "warrior"]) == 8
    assert balance.die_for(["mage"]) == 4 and balance.die_for([]) == 4


def test_i_cataloghi_dell_estensione_si_sovrappongono_a_quelli_di_serie() -> None:
    """`ANTI_PSIONIST` (e l'alias), la classe in `anti_classes` e le combinazioni dell'obiettivo SPERIMENTATORE arrivano con l'estensione."""
    assert "PSIONIST" not in tables.read("equipment", [CORE, *CLASSIC])["anti_classes"]
    assert tables.read("equipment", [CORE, *CLASSIC, EXT])["anti_classes"] == {"FIGHTER": "warrior", "PSIONIST": "psi"}
    assert "ANTI_PSIONIST" not in tables.read("flags", [CORE, *CLASSIC])["object_extra"]
    assert tables.read("flags", [CORE, *CLASSIC, EXT])["object_extra"]["ANTI_PSIONIST"]["aliases"] == ["ANTI_PSI"]
    assert ["warrior", "psi"] in tables.read("objective_combos", [CORE, *CLASSIC, EXT])["combos"] and ["warrior", "psi"] not in tables.read("objective_combos", [CORE, *CLASSIC])["combos"]
