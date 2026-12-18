"""Il profilo del client italiano (`definitions/tables/gmcp.yaml`): valori di serie, un mondo li cambia, `validate` li controlla."""

from __future__ import annotations

from pathlib import Path

from pachimud.character.race.enums import ResistanceFlags
from pachimud.config import tables
from pachimud.config.gmcp import profile
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.content.validate import validate_content
from pachimud.object.enums import ObjectType, ObjectWearPosition


def test_i_valori_di_serie() -> None:
    """Le scale hanno i gradini che il codice aveva, i nomi sono quelli degli enum e `Char.Eq.Get` ha i suoi 23 indici piu' due."""
    assert [s.limit for s in profile.alignment.steps] == [-900, -500, -351, -100, 100, 350, 500, 900]
    assert len(profile.armor.steps) == 13 and len(profile.bonus.steps) == 7 and profile.hour.beyond == "notte"
    assert list(profile.slots)[:3] == ["LIGHT", "FINGER_L", "FINGER_R"] and len(profile.slots) == 25
    assert set(profile.slots) <= ObjectWearPosition.__members__.keys() and set(profile.object_types) <= ObjectType.__members__.keys()
    assert set(profile.resistances) <= ResistanceFlags.__members__.keys()
    assert profile.wear_loss.pick(0).usage == "perfetto" and profile.wear_loss.pick(0.1).usage == "leggera" and profile.wear_loss.pick(1).usage == "grave"


def test_un_mondo_cambia_il_profilo(tmp_path: Path) -> None:
    """Un `tables/gmcp.yaml` del mondo fonde le mappe voce per voce e lascia il resto."""
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "gmcp.yaml").write_text("language_names:\n  common: \"volgare\"\nwords:\n  \"yes\": \"certo\"\n")
    try:
        tables.apply_tables([PACKAGED_DEFINITIONS, tmp_path])
        assert profile.language_names["common"] == "volgare" and profile.language_names["elvish"] == "elfico"
        assert profile.words.yes == "certo" and profile.words.no == "no"
    finally:
        tables.apply_tables()
    assert profile.language_names["common"] == "comune" and profile.words.yes == "si"


def test_validate_controlla_il_profilo(tmp_path: Path) -> None:
    """Soglie nell'ordine sbagliato, una posizione o un tipo che non esistono e un `look_types` incompleto sono segnalati."""
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "gmcp.yaml").write_text(
        "condition:\n  steps: [{limit: 10, name: a}, {limit: 50, name: b}]\n  beyond: c\n"
        "slots:\n  TESTA: \"testa\"\n"
        "object_types:\n  SPADA: \"SPADA\"\n"
        "look_types:\n  -object: ~\n")
    errors = [i.message for i in validate_content([PACKAGED_DEFINITIONS, tmp_path]).issues if i.level == "error"]
    assert any("gmcp.condition" in m and "decrescenti" in m for m in errors)
    assert any("gmcp.slots: 'TESTA'" in m for m in errors) and any("gmcp.object_types: 'SPADA'" in m for m in errors)
    assert any("gmcp.look_types: manca object" in m for m in errors)
