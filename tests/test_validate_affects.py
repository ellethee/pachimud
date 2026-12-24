"""`validate`: i nomi in `affects` di un oggetto e in `targets` di una magia sono quelli che il gioco legge."""

from pathlib import Path

from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.content import validate_content


def _world(root: Path, affects: str, targets: str) -> Path:
    """Una zona con un oggetto e una magia, con i campi da provare."""
    zone = root / "zones" / "za"
    zone.mkdir(parents=True)
    (zone / "zone.yaml").write_text("zone_id: za\nvnum: 7200\nname: za\nbuilder: t\nbottom_vnum: 720000\ntop_vnum: 720099\n")
    (zone / "rooms.yaml").write_text("rooms:\n  - {vnum: 720000, name: a, description: d}\n")
    (zone / "objects.yaml").write_text(
        "objects:\n  - {vnum: 720010, object_type: WEAPON, keywords: s, short_description: s, long_description: s, weight: 1,\n"
        f"     affects: {affects}}}\n"
    )
    (root / "skills").mkdir()
    (root / "skills" / "scintilla.yaml").write_text(
        f"skill_id: scintilla\nkind: spell\nname: scintilla\nlevels: {{mage: 3}}\nmana: 5\nbeats: 6\ntargets: {targets}\n"
        "effects: [{type: damage, amount: 'dice(level, 4)'}]\n"
    )
    return root


def _codes(root: Path) -> dict[str, list[str]]:
    """Il rapporto di `validate`: codice -> messaggi."""
    found: dict[str, list[str]] = {}
    for issue in validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, root], "en").issues:
        found.setdefault(issue.code, []).append(issue.message)
    return found


def test_a_misspelled_affect_is_reported_with_a_suggestion(tmp_path: Path) -> None:
    found = _codes(_world(tmp_path, "{HITROL: 2, STR: 1}", "[CHAR_ROOM]"))
    assert len(found["affect-unknown"]) == 1 and "HITROL" in found["affect-unknown"][0] and "HITROLL" in found["affect-unknown"][0]
    assert "schema" not in found


def test_known_affects_pass_with_or_without_the_apply_prefix(tmp_path: Path) -> None:
    found = _codes(_world(tmp_path, "{APPLY_STR: 1, hitroll: 1, SAVING_SPELL: -1, 'WEAPON_SPELL:scintilla': 1}", "[CHAR_ROOM]"))
    assert "affect-unknown" not in found and "skill-unknown" not in found


def test_a_weapon_spell_must_exist(tmp_path: Path) -> None:
    found = _codes(_world(tmp_path, "{'WEAPON_SPELL:nonesiste': 1}", "[CHAR_ROOM]"))
    assert "nonesiste" in found["skill-unknown"][0]


def test_an_unknown_target_is_a_schema_error(tmp_path: Path) -> None:
    found = _codes(_world(tmp_path, "{}", "[CHAR_ROM]"))
    assert any("targets.0" in m for m in found["schema"])
