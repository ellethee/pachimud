"""Costruisce `PachiMudLet.mpackage` (pacchetto di Mudlet) dai sorgenti Lua di questa cartella.

Uso: `uv run python tools/mudlet/pachimudlet/build.py [--out cartella]` (default `dist/` qui accanto).
I file `lua/NN-nome.lua` diventano gli script del pacchetto, nell'ordine del numero; `config.lua` e'
copiato com'e'. Per installarlo: in Mudlet, Toolbox -> Package Manager -> Install, e scegli il file.
"""

import argparse
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent


def package_name(config: str) -> str:
    """Il nome del pacchetto (`mpackage`) scritto in `config.lua`."""
    found = re.search(r"mpackage\s*=\s*\[\[(.+?)\]\]", config)
    if not found:
        raise ValueError("config.lua non ha `mpackage = [[nome]]`")
    return found.group(1)


def lua_scripts(lua_dir: Path) -> list[tuple[str, str]]:
    """Gli script in ordine di numero: `(nome, codice)`; `10-logic.lua` -> `logic`."""
    scripts = []
    for path in sorted(lua_dir.glob("*.lua")):
        name = re.sub(r"^\d+-", "", path.stem)
        scripts.append((name, path.read_text(encoding="utf-8")))
    return scripts


def _text(parent: ET.Element, tag: str, text: str = "") -> ET.Element:
    """Aggiunge `<tag>text</tag>` a `parent`."""
    element = ET.SubElement(parent, tag)
    element.text = text
    return element


def build_xml(package: str, scripts: list[tuple[str, str]]) -> str:
    """L'XML di Mudlet: un gruppo di script col nome del pacchetto e uno script per ogni file Lua."""
    root = ET.Element("MudletPackage", version="1.001")
    for empty in ("TriggerPackage", "TimerPackage", "AliasPackage", "ActionPackage"):
        ET.SubElement(root, empty)
    script_package = ET.SubElement(root, "ScriptPackage")
    group = ET.SubElement(script_package, "ScriptGroup", isActive="yes", isFolder="yes")
    _text(group, "name", package)
    _text(group, "packageName", package)
    _text(group, "script")
    ET.SubElement(group, "eventHandlerList")
    for name, code in scripts:
        script = ET.SubElement(group, "Script", isActive="yes", isFolder="no")
        _text(script, "name", name)
        _text(script, "packageName")
        _text(script, "script", code)
        ET.SubElement(script, "eventHandlerList")
    ET.SubElement(root, "KeyPackage")
    _text(ET.SubElement(root, "HelpPackage"), "helpURL")
    ET.indent(root, space="\t")
    body = ET.tostring(root, encoding="unicode")
    return '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE MudletPackage>\n' + body + "\n"


def build(out_dir: Path, src_dir: Path = HERE) -> Path:
    """Scrive `<out_dir>/<mpackage>.mpackage` (zip con `config.lua` e l'XML) e ne ritorna il percorso."""
    config = (src_dir / "config.lua").read_text(encoding="utf-8")
    package = package_name(config)
    xml = build_xml(package, lua_scripts(src_dir / "lua"))
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{package}.mpackage"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("config.lua", config)
        archive.writestr(f"{package}.xml", xml)
    return target


def main() -> None:
    """Riga di comando: costruisce il pacchetto e stampa dove l'ha messo."""
    parser = argparse.ArgumentParser(description="Costruisce PachiMudLet.mpackage")
    parser.add_argument("--out", type=Path, default=HERE / "dist", help="cartella di destinazione (default: dist/)")
    print(build(parser.parse_args().out))


if __name__ == "__main__":
    main()
