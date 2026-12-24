"""Contenuti a strati (estendere o sostituire per id) e estensioni Python."""

import sys
from pathlib import Path

import pytest
import yaml

from pachimud.config.layers import deep_merge, load_layered
from pachimud.extensions import load_extensions
from pachimud.i18n.translator import Translator
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data), encoding="utf-8")


def test_deep_merge_merges_dicts_and_replaces_lists() -> None:
    assert deep_merge({"a": {"x": 1, "y": 2}, "l": [1, 2]}, {"a": {"y": 3}, "l": [9]}) == {"a": {"x": 1, "y": 3}, "l": [9]}


def test_later_layer_adds_replaces_and_extends_by_id(tmp_path: Path) -> None:
    base, mod = tmp_path / "base", tmp_path / "mod"
    write(base / "classes" / "mage.yaml", {"class_id": "mage", "name": "Mage", "abbreviation": "Mu", "magic_order": 0})
    write(base / "classes" / "thief.yaml", {"class_id": "thief", "name": "Thief"})
    write(mod / "classes" / "mage.yaml", {"class_id": "mage", "extends": "mage", "name": "Archmage"})  # estende
    write(mod / "classes" / "thief.yaml", {"class_id": "thief", "name": "Rogue"})  # sostituisce
    write(mod / "classes" / "bard.yaml", {"class_id": "bard", "name": "Bard"})  # nuovo
    items = load_layered([base, mod], "classes", "class_id")
    assert items["mage"] == {"class_id": "mage", "name": "Archmage", "abbreviation": "Mu", "magic_order": 0}
    assert items["thief"] == {"class_id": "thief", "name": "Rogue"} and items["bard"]["name"] == "Bard"


def test_extends_an_undefined_id_fails(tmp_path: Path) -> None:
    import pytest

    write(tmp_path / "classes" / "x.yaml", {"class_id": "x", "extends": "nope"})
    with pytest.raises(ValueError, match="nope"):
        load_layered([tmp_path], "classes", "class_id")


def test_locale_layers_override_keys(tmp_path: Path) -> None:
    write(tmp_path / "base" / "en" / "a.yaml", {"hello": "Hi", "bye": "Bye"})
    write(tmp_path / "mod" / "en" / "b.yaml", {"hello": "Hello there", "new": "New"})
    tr = Translator.load([tmp_path / "base", tmp_path / "mod", tmp_path / "senza_locales"], "en")
    assert (tr.t("hello"), tr.t("bye"), tr.t("new")) == ("Hello there", "Bye", "New")


def test_real_content_loads_through_layers(tmp_path: Path) -> None:
    """Le classi del repo, con uno strato che ne rinomina una e ne aggiunge una."""
    from fakes import NS

    from pachimud.character.classes.manager import ClassManager

    write(tmp_path / "classes" / "mage.yaml", {"class_id": "mage", "extends": "mage", "name": "Archmage"})
    write(tmp_path / "classes" / "warrior.yaml", {"class_id": "warrior", "disabled": True})
    manager = ClassManager(NS(cfg=NS(definition_roots=[PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, tmp_path])))
    manager.load_classes()
    assert manager.classes["mage"].name == "Archmage" and manager.classes["mage"].index == 0
    assert "warrior" not in manager.classes and len(manager.classes) == 9


def test_python_extensions_are_imported_and_registered(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "my_ext.py").write_text(
        "from pachimud.command.registry import command\n"
        "CALLED = []\n"
        "@command('zorp')\n"
        "def zorp(character, *_): pass\n"
        "def register(): CALLED.append(1)\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    from pachimud.command.registry import COMMANDS

    assert load_extensions(["my_ext"]) == ["my_ext"] and "zorp" in COMMANDS
    assert sys.modules["my_ext"].CALLED == [1]
    COMMANDS.pop("zorp", None)


def test_a_zone_can_be_extended_from_another_layer(tmp_path: Path, make_cfg) -> None:
    """`extends_zone`: stanze, oggetti e reset di un altro strato si aggiungono a una zona; stesso vnum = sostituisce."""
    from pachimud.server.pachimud_server import PachimudServer

    ext = tmp_path / "mod" / "zones" / "ravn_ext"
    write(ext / "zone.yaml", {"zone_id": "ravn_ext", "vnum": 499, "name": "ext", "builder": "x", "bottom_vnum": 400000,
                              "top_vnum": 400099, "extends_zone": 400})
    write(ext / "objects.yaml", {"objects": [
        {"vnum": 400990, "keywords": "gemma", "short_description": "una gemma", "long_description": "Una gemma.",
         "object_type": "TREASURE", "wear_flags": ["TAKE"]},
        {"vnum": 400010, "keywords": "stoccafisso", "short_description": "uno stoccafisso ESTESO",
         "long_description": "x", "object_type": "FOOD", "wear_flags": ["TAKE"], "hours": 5},
    ]})
    write(ext / "resets.yaml", {"resets": {"objects": [{"obj_vnum": 400990, "max_existing": 1, "room_vnum": 400000, "room_limit": 1}]}})
    cfg = make_cfg(extra_definition_paths=[str(tmp_path / 'mod')])
    srv = PachimudServer(cfg)
    srv.zone_manager.load_zone_by_room(400000)
    assert srv.object_manager.objects_protos[400010].short_description == "uno stoccafisso ESTESO"
    assert any(o.vnum == 400990 for o in srv.zone_manager.rooms[400000].objects_present)
    assert 400000 in srv.zone_manager.rooms and len([z for z in srv.zone_manager.zones.values() if not z.prototypes_only]) == 1  # solo Ravnfjord: le lande sono in examples/wild


def test_plus_and_minus_keys_add_and_remove_list_items() -> None:
    """`+campo` aggiunge alla lista di base (senza doppioni, anche liste di liste), `-campo` toglie; senza base partono da vuoto."""
    from pachimud.config.layers import deep_merge

    base = {"a": [1, 2], "c": [["x"], ["y"]]}
    merged = deep_merge(base, {"+a": [2, 3], "-c": [["x"]], "+c": [["z"]], "+n": [9]})
    assert merged == {"a": [1, 2, 3], "c": [["y"], ["z"]], "n": [9]}
    assert deep_merge(base, {"a": [7]})["a"] == [7]  # senza segno la lista si sostituisce come prima


def test_relative_content_paths_follow_the_config_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`definition_path` ed `extra_definition_paths` relativi valgono rispetto al file di config, non alla cartella da cui si lancia."""
    from pachimud.config.loader import load_pachimud_config
    from pachimud.content.validate import roots_from_config

    conf = tmp_path / "conf"
    conf.mkdir()
    cfg = conf / "pachimud.yaml"
    cfg.write_text("start_room: 1\ndefinition_path: defs\nextra_definition_paths: [more, /abs/elsewhere]\n")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    loaded = load_pachimud_config(cfg)
    assert loaded.definition_path == str(conf / "defs")
    assert loaded.extra_definition_paths == [str(conf / "more"), "/abs/elsewhere"]
    roots, _ = roots_from_config(cfg)
    assert conf / "defs" in roots and conf / "more" in roots


def test_una_razza_disabled_toglie_quella_gia_definita(tmp_path: Path) -> None:
    """`disabled: true` in uno strato toglie la razza come per le classi; la razza di ripiego diventa la prima in ordine alfabetico."""
    from fakes import NS

    from pachimud.character.race.manager import RaceManager

    roots = [PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, tmp_path]
    write(tmp_path / "races" / "human.yaml", {"race_id": "human", "disabled": True})
    manager = RaceManager(NS(cfg=NS(definition_roots=roots, start_room=1)))
    manager.load_races()
    assert "human" not in manager.races and "elf" in manager.races
    assert manager.fallback_id() == min(manager.races)


def test_la_razza_di_ripiego_e_quella_di_balance() -> None:
    """Con la razza `human` il ripiego e' lei; una razza di ripiego che non c'e' lascia la prima in ordine alfabetico."""
    from fakes import NS

    from pachimud.character.race.manager import RaceManager
    from pachimud.config.balance import balance

    manager = RaceManager(NS(cfg=NS(definition_roots=[PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS], start_room=1)))
    manager.load_races()
    assert balance.character.fallback_race == "human" and manager.fallback_id() == "human"
    manager.races.pop("human")
    assert manager.fallback_id() == min(manager.races)
