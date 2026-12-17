"""Il catalogo delle estensioni nella documentazione (`docs/catalogo-estensioni.md`) elenca tutti i sistemi di `pachimud/extras`."""

import re
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_every_extra_has_a_row_in_the_catalog() -> None:
    """Un'estensione nuova va aggiunta al catalogo (e una tolta ne esce)."""
    extras = {p.parent.name for p in (ROOT / "src" / "pachimud" / "extras").glob("*/__init__.py")}
    rows = set(re.findall(r"^\| `(\w+)` \|", (ROOT / "docs" / "catalogo-estensioni.md").read_text(), re.MULTILINE))
    assert rows == extras
