"""I testi che le estensioni chiedono con `f"{P}.<chiave>"` esistono nei cataloghi (il finto traduttore dei test restituisce la chiave: un errore qui si vede solo in gioco)."""

import re
from pathlib import Path

from pachimud.i18n.translator import Translator

ROOT = Path(__file__).parent.parent
EXTRAS = ROOT / "src" / "pachimud" / "extras"
KEY = re.compile(r'f?"(\{P\}|commands\.[a-z_]+)\.([a-z_]+(?:\.[a-z_]+)*)')


def _catalog() -> set[str]:
    """Le chiavi di tutte le lingue, con i contenuti di serie e le cartelle `definitions` di ogni estensione."""
    dirs = [ROOT / "src" / "pachimud" / "definitions" / "locales"] + sorted(EXTRAS.glob("*/definitions/locales"))
    tr = Translator.load(dirs, "it")
    return {k for cat in tr.catalogs.values() for k in cat}


def test_every_text_asked_by_an_extension_exists() -> None:
    keys = _catalog()
    missing: list[str] = []
    for path in sorted(EXTRAS.glob("*/*.py")):
        src = path.read_text(encoding="utf-8")
        group = re.search(r'^GROUP = "([^"]*)"', src, re.M)
        decl = re.search(r'^P = f?"([^"]*)"', src, re.M)
        prefix = decl.group(1).replace("{GROUP}", group.group(1) if group else "") if decl else None
        for m in KEY.finditer(src):
            base = prefix if m.group(1) == "{P}" else m.group(1)
            if base is None:
                continue
            wanted = f"{base}.{m.group(2)}"
            if not any(k == wanted or k.startswith(wanted) for k in keys):
                missing.append(f"{path.relative_to(ROOT)}: {wanted}")
    assert not missing, missing
