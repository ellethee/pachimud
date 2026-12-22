"""Il pacchetto di Mudlet (`tools/mudlet/pachimudlet`): si costruisce, l'XML e' valido e le prove Lua passano."""

import importlib.util
import shutil
import subprocess
import zipfile
from pathlib import Path
from types import ModuleType
from xml.etree import ElementTree as ET

import pytest

PACKAGE = Path(__file__).resolve().parents[1] / "tools" / "mudlet" / "pachimudlet"
LUA = shutil.which("lua5.1") or shutil.which("lua")
needs_lua = pytest.mark.skipif(LUA is None, reason="serve `lua` (5.1) per provare gli script")


def _builder() -> ModuleType:
    """Carica `build.py` (una cartella di strumenti, non un pacchetto Python)."""
    spec = importlib.util.spec_from_file_location("pachimudlet_build", PACKAGE / "build.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_il_pacchetto_si_costruisce_con_config_e_script_in_ordine(tmp_path: Path) -> None:
    target = _builder().build(tmp_path)
    assert target.name == "PachiMudLet.mpackage"
    with zipfile.ZipFile(target) as archive:
        assert sorted(archive.namelist()) == ["PachiMudLet.xml", "config.lua"]
        root = ET.fromstring(archive.read("PachiMudLet.xml"))
        assert "mpackage = [[PachiMudLet]]" in archive.read("config.lua").decode()
    group = root.find("ScriptPackage/ScriptGroup")
    assert group is not None
    assert [e.findtext("name") for e in group.findall("Script")] == ["compat", "logic", "lists", "mapper", "ui", "window", "panel", "chat"]


@needs_lua
def test_gli_script_hanno_una_sintassi_valida(tmp_path: Path) -> None:
    target = _builder().build(tmp_path)
    with zipfile.ZipFile(target) as archive:
        root = ET.fromstring(archive.read("PachiMudLet.xml"))
    for script in root.iter("Script"):
        source = tmp_path / f"{script.findtext('name')}.lua"
        source.write_text(script.findtext("script") or "", encoding="utf-8")
        assert LUA is not None
        done = subprocess.run([LUA, "-e", f"assert(loadfile({str(source)!r}))"], capture_output=True, text=True)
        assert done.returncode == 0, done.stderr


@needs_lua
def test_le_prove_lua_con_mudlet_finto_passano() -> None:
    assert LUA is not None
    done = subprocess.run([LUA, "tests/run.lua"], cwd=PACKAGE, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
