"""Il catalogo delle estensioni nella documentazione (`docs/catalogo-estensioni.md`) elenca tutti i sistemi di `pachimud/extras`."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


def test_every_extra_has_a_row_in_the_catalog() -> None:
    """Un'estensione nuova va aggiunta al catalogo (e una tolta ne esce)."""
    extras = {p.parent.name for p in (ROOT / "src" / "pachimud" / "extras").glob("*/__init__.py")}
    rows = set(re.findall(r"^\| `(\w+)` \|", (ROOT / "docs" / "catalogo-estensioni.md").read_text(), re.MULTILINE))
    assert rows == extras


@pytest.mark.parametrize("config", ["pachimud.yaml.example", "docker/pachimud.yaml.template"])
def test_every_extra_is_enabled_in_the_shipped_configs(config: str) -> None:
    """L'esempio e il template Docker accendono tutti i sistemi: uno nuovo va aggiunto a entrambi."""
    line = re.search(r"^extensions: \[(.*?)\]", (ROOT / config).read_text(), re.MULTILINE)
    assert line is not None
    extras = {p.parent.name for p in (ROOT / "src" / "pachimud" / "extras").glob("*/__init__.py")}
    names = [n.strip() for n in line.group(1).split(",")]
    assert "pachimud.packs.classic" in names  # i contenuti di serie: senza, il server non ha ne' classi ne' skill
    assert {n.removeprefix("pachimud.extras.") for n in names if n != "pachimud.packs.classic"} == extras
