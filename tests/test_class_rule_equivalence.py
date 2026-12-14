"""Equivalenza delle regole di classe (F12.1, parte B): spostare gli id delle classi scritti nel codice (`"monk" in ch.levels`) nei campi e
nelle capacita' delle classi non cambia nulla per le classi di serie e le loro combinazioni.

La fotografia (`tests/data/class_rules.json.gz`) la scrive `tests/class_rule_snapshot.py` in un processo a parte, presa prima dello
spostamento. Cambiare di proposito una regola vuol dire rifarla: `uv run python -I tests/class_rule_snapshot.py | gzip -9n > tests/data/class_rules.json.gz`."""

import gzip
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).parent
with gzip.open(HERE / "data" / "class_rules.json.gz", "rt", encoding="utf-8") as _fh:
    OLD: dict[str, dict[str, Any]] = json.load(_fh)


@pytest.fixture(scope="module")
def taken() -> dict[str, Any]:
    """La fotografia di adesso, in un processo pulito."""
    out = subprocess.run([sys.executable, "-I", str(HERE / "class_rule_snapshot.py")], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


@pytest.mark.parametrize("rule", sorted(OLD))
def test_class_rule_is_identical_to_the_snapshot(rule: str, taken: dict[str, Any]) -> None:
    """Ogni regola, caso per caso (le prime differenze, leggibili)."""
    old, new = OLD[rule], taken.get(rule, {})
    keys = [k for k in dict.fromkeys([*old, *new]) if old.get(k) != new.get(k)]
    assert [f"{k}: {old.get(k)!r:.300} -> {new.get(k)!r:.300}" for k in keys[:10]] == []
