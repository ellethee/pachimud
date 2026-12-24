"""Il pacchetto `pachimud.packs.base` (il minimo da giocare) e `pachimud.packs.classic`, che lo comprende e vi aggiunge il resto."""

from pathlib import Path

from pachimud.character.classes.overlay import apply_skill_overlay, load_class_overlays
from pachimud.config.layers import load_layered
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.content.validate import validate_content
from pachimud.extensions import definitions_paths
from pachimud.packs import base, classic

BASE_ROOTS = [PACKAGED_DEFINITIONS, base.definitions_path]
CLASSIC_ROOTS = [PACKAGED_DEFINITIONS, *classic.definitions_path]


def _playable_races(roots: list[Path]) -> set[str]:
    """Gli id delle razze che un giocatore puo' scegliere."""
    return {rid for rid, data in load_layered(roots, "races", "race_id").items() if not data.get("mob_only") and not data.get("disabled")}


def test_la_base_da_sola_ha_quattro_razze_e_quattro_classi() -> None:
    assert _playable_races(BASE_ROOTS) == {"human", "elf", "dwarf", "halfling"}
    assert set(load_class_overlays(BASE_ROOTS)) == {"warrior", "cleric", "mage", "thief"}


def test_la_base_da_sola_si_valida_senza_errori() -> None:
    report = validate_content(BASE_ROOTS, "en", [], start_room=None)
    assert [(i.code, i.message) for i in report.errors] == []
    assert [(i.code, i.message) for i in report.warnings] == []


def test_classic_comprende_base_e_la_aggiunge_una_volta_sola() -> None:
    own = classic.definitions_path[-1]
    assert definitions_paths(["pachimud.packs.classic"]) == [base.definitions_path, own]
    assert definitions_paths(["pachimud.packs.base", "pachimud.packs.classic"]) == [base.definitions_path, own]
    assert definitions_paths(["pachimud.packs.classic", "pachimud.packs.base"]) == [base.definitions_path, own]


def test_classic_aggiunge_le_altre_classi_e_le_loro_razze_alla_base() -> None:
    assert set(load_class_overlays(CLASSIC_ROOTS)) >= {"warrior", "cleric", "mage", "thief", "barbarian", "druid", "monk", "paladin", "ranger", "sorcerer"}
    assert {"gnome", "drow", "half_orc"} <= _playable_races(CLASSIC_ROOTS)
    assert not {"gnome", "drow", "half_orc"} & _playable_races(BASE_ROOTS)


def _bash_levels(roots: list[Path]) -> dict[str, int]:
    """A che livello ogni classe impara `bash`, con le fette delle classi applicate (come fa il gestore delle skill)."""
    skill = load_layered(roots, "skills", "skill_id")["bash"]
    apply_skill_overlay("bash", skill, load_class_overlays(roots))
    return skill["levels"]


def test_le_skill_di_base_le_imparano_in_classic_anche_le_altre_classi() -> None:
    assert set(_bash_levels(BASE_ROOTS)) == {"warrior"}
    assert {"warrior", "barbarian", "paladin", "ranger"} <= set(_bash_levels(CLASSIC_ROOTS))


def _kick_formulas(roots: list[Path]) -> str:
    """Il testo delle azioni di `kick` (per cercarvi i nomi delle classi)."""
    return str(load_layered(roots, "skills", "skill_id")["kick"]["action"])


def test_il_calcio_dei_monaci_e_dei_barbari_e_in_classic_non_in_base() -> None:
    assert "monk" not in _kick_formulas(BASE_ROOTS) and "barbarian" not in _kick_formulas(BASE_ROOTS)
    assert "monk" in _kick_formulas(CLASSIC_ROOTS) and "barbarian" in _kick_formulas(CLASSIC_ROOTS)
