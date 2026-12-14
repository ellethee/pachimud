"""Equivalenza dei cataloghi di dati (F11.12 punto 3): flag, obiettivi, spec_proc, tabelle dell'equipaggiamento, tipi d'attacco e numeri
delle classi restano quelli fotografati prima di spostarli dal Python ai YAML di `definitions/tables/`, e cosi' quello che ne deriva
(risoluzione di nomi e alias, slot scelto da `wear`, restrizioni, messaggi di colpo, esito di `validate`).

La fotografia (`tests/data/tables.json.gz`) la scrive `tests/table_snapshot.py` in un processo a parte. Cambiare di proposito un valore vuol
dire rifarla: `uv run python -I tests/table_snapshot.py | gzip -9 > tests/data/tables.json.gz`."""

import gzip
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).parent
SECTIONS = ("flags", "objectives", "specs", "equipment", "attacks", "classes")


@pytest.fixture(scope="module")
def taken() -> dict[str, Any]:
    """La fotografia di adesso, in un processo pulito."""
    out = subprocess.run([sys.executable, "-I", str(HERE / "table_snapshot.py")], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def _differences(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """Le prime differenze fra due mappe (chiave: prima -> dopo), leggibili."""
    keys = [k for k in dict.fromkeys([*old, *new]) if old.get(k) != new.get(k)]
    return [f"{k}: {old.get(k)!r:.300} -> {new.get(k)!r:.300}" for k in keys[:10]] + ([f"... e altre {len(keys) - 10}"] if len(keys) > 10 else [])


@pytest.mark.parametrize("section", SECTIONS)
def test_catalog_is_identical_to_the_snapshot(section: str, taken: dict[str, Any]) -> None:
    """Ogni sezione della fotografia, chiave per chiave."""
    with gzip.open(HERE / "data" / "tables.json.gz", "rt", encoding="utf-8") as fh:
        old = json.load(fh)[section]
    assert _differences(old, taken[section]) == []
