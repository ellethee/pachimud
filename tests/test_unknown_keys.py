"""D22: `validate` avvisa delle chiavi YAML sconosciute (senza vietarle) e `pachimud.yaml` e' letto senza chiavi doppie."""

from pathlib import Path

import pytest
import yaml

from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.content import validate_content
from pachimud.config.schema.pachimud import PachimudConfig


def _put(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_validate_warns_about_unknown_keys_with_a_suggestion(tmp_path: Path) -> None:
    _put(tmp_path, "zones/zk/zone.yaml", "zone_id: zk\nvnum: 7090\nname: zk\nbuilder: t\nbottom_vnum: 709000\ntop_vnum: 709099\n")
    _put(tmp_path, "zones/zk/rooms.yaml", "rooms:\n  - {vnum: 709000, name: a, desciption: d, 'x-note': ok}\n")
    _put(tmp_path, "zones/zk/mobs.yaml", "mobs:\n  - {vnum: 709001, keywrds: m, keywords: m, short_description: m, extra_tool: 1}\n")
    _put(tmp_path, "skills/zz.yaml", "skill_id: zz\nname: zz\nmanacost: 3\n")
    report = validate_content([PACKAGED_DEFINITIONS, tmp_path], "en")
    found = {i.message.split("'")[1]: i.message for i in report.warnings if i.code == "unknown-key"}
    assert "forse volevi 'description'" in found["desciption"]
    assert "forse volevi 'keywords'" in found["keywrds"]
    assert "manacost" in found and "x-note" not in found
    known = validate_content([PACKAGED_DEFINITIONS, tmp_path], "en", options={"known_keys": ["extra_tool"]})
    assert "extra_tool" not in {i.message.split("'")[1] for i in known.warnings if i.code == "unknown-key"}


def test_the_packaged_content_has_no_unknown_keys() -> None:
    assert not [i for i in validate_content([PACKAGED_DEFINITIONS], "en").issues if i.code == "unknown-key"]


def test_duplicate_yaml_keys_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "c.yaml"
    path.write_text("a: 1\na: 2\n", encoding="utf-8")
    with pytest.raises(yaml.YAMLError, match="duplicat"):
        load_yaml(path, dict)


def test_unknown_key_in_pachimud_yaml_is_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    from pachimud.config.loader import load_pachimud_config

    text = Path("pachimud.yaml.example").read_text(encoding="utf-8") + "\nsecuriy: {x: 1}\n"
    path = tmp_path / "p.yaml"
    path.write_text(text, encoding="utf-8")
    load_pachimud_config(path)
    assert any("securiy" in r.message and "security" in r.message for r in caplog.records)
