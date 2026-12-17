"""I numeri di gioco delle estensioni (`definitions/tables/<estensione>.yaml`): valori di serie dal file, un mondo li cambia con un suo strato."""

import importlib
from pathlib import Path

import pytest

from pachimud import registries
from pachimud.config import tables
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.spec.catalog import status

EXTRAS = Path(__file__).resolve().parents[1] / "src" / "pachimud" / "extras"
WITH_BALANCE = sorted(p.parent.name for p in EXTRAS.glob("*/balance.py"))


@pytest.mark.parametrize("name", WITH_BALANCE)
def test_i_valori_di_serie_sono_quelli_del_file(name: str) -> None:
    with registries.isolated():
        module = importlib.reload(importlib.import_module(f"pachimud.extras.{name}.balance"))
        written = tables.parse(EXTRAS / name / "definitions" / "tables" / f"{name}.yaml")
        assert module.balance == module.Balance.model_validate(written)
        tables.MODELS.pop(name, None)


def test_un_mondo_cambia_solo_le_righe_che_scrive(tmp_path: Path) -> None:
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "dragonlore.yaml").write_text("fee: 7\n")
    before = tables.current_roots()
    module = importlib.reload(importlib.import_module("pachimud.extras.dragonlore.balance"))
    balance = module.balance
    try:
        tables.apply_tables([PACKAGED_DEFINITIONS, tmp_path])
        assert (balance.fee, balance.reduction) == (7, 40)
        tables.apply_tables([PACKAGED_DEFINITIONS])
        assert balance.fee == 5000
    finally:
        tables.apply_tables(before)


@pytest.mark.parametrize(
    ("extension", "kind", "spec"),
    [("casino", "room", "casa_da_gioco"), ("dragonlore", "mob", "saggio_dei_draghi"), ("favor", "room", "altare"), ("invasion", "mob", "fabbro"), ("bounty", "room", "guarnigione")],
)
def test_le_spec_senza_codice_sono_implementate_dal_catalogo(extension: str, kind: str, spec: str) -> None:
    """Una spec che serve solo a marcare un mob o una stanza e' una riga di `tables/specs.yaml` dell'estensione, senza Python."""
    with tables.trial([PACKAGED_DEFINITIONS, EXTRAS / extension / "definitions"]):
        assert status(kind, spec) == "implemented"
