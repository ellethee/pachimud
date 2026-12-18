"""Obiettivi legati al personaggio: DURO E PURO (livello 50 senza velocita') e SPERIMENTATORE (combo particolare all'adepto)."""

from typing import Any

import pytest

from pachimud.character import leveling
from pachimud.objectives import service as svc
from pachimud.skill.effects import apply_affect
from test_objectives import _pg


@pytest.fixture(autouse=True)
def _clean() -> None:
    svc.DIRTY.clear()


def _level_up(monkeypatch: pytest.MonkeyPatch, defs: dict[str, Any], classes: dict[str, int], top: int, hasted: bool = False) -> Any:
    """Un personaggio con le classi date che sale di livello con `max_level` = `top`."""
    ch, _ = _pg()
    ch.class_levels, ch.experience = dict(classes), 10
    ch.class_defs = {cid: defs[cid] for cid in classes if cid in defs}  # come `ensure_body`: le capacita' (`pure`) si leggono da qui
    if hasted:
        apply_affect(ch, "HASTE", 5, {})
    for name, value in (("exp_for", lambda *a: 1), ("race_max", lambda *a: 51), ("advance_level", lambda *a: None), ("set_title", lambda *a: None), ("max_level", lambda c: top)):
        monkeypatch.setattr(leveling, name, value)
    assert leveling.gain_level(ch, next(iter(classes)))
    return ch


def _counters(ch: Any) -> dict[str, int]:
    return svc.data(ch.player.account)["counters"]


@pytest.mark.parametrize("classes, top, hasted, expected", [
    ({"warrior": 49}, 50, False, 1),
    ({"paladin": 49}, 50, True, None),  # ha ricevuto velocita'
    ({"mage": 49}, 50, False, None),  # classe non ammessa
    ({"warrior": 49, "thief": 20}, 50, False, None),  # combo con una classe non ammessa
    ({"ranger": 40}, 41, False, None),  # non ancora al 50
])
def test_duro_e_puro(monkeypatch: pytest.MonkeyPatch, stock_classes: dict[str, Any], classes: dict[str, int], top: int, hasted: bool, expected: int | None) -> None:
    assert _counters(_level_up(monkeypatch, stock_classes, classes, top, hasted)).get("pure_fifties") == expected


def test_haste_is_remembered_on_the_character() -> None:
    ch, _ = _pg()
    apply_affect(ch, "SANCTUARY", 5, {})
    assert "hasted" not in ch.trigger_vars
    apply_affect(ch, "HASTE", 5, {})
    assert ch.trigger_vars["hasted"] == "1"


@pytest.mark.parametrize("classes, expected", [
    ({"ranger": 40, "cleric": 20}, 1),  # combo particolare, ordine indifferente
    ({"warrior": 40, "thief": 20}, None),  # combo comune
    ({"warrior": 40}, None),  # classe singola
])
def test_sperimentatore(monkeypatch: pytest.MonkeyPatch, stock_classes: dict[str, Any], classes: dict[str, int], expected: int | None) -> None:
    assert _counters(_level_up(monkeypatch, stock_classes, classes, 41)).get("combos_completed") == expected
