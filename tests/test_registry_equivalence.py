"""Equivalenza dei registri dei punti di estensione (F11.12 punto 5): passarli su un registro comune non cambia ne' cosa contengono dopo il
caricamento (chiavi, modulo d'origine, ordine) ne' cosa fanno `snapshot`/`restore`/`unregister_module`/`isolated`.

Le fotografie (`tests/data/registries_*.json.gz`) le scrive `tests/registry_snapshot.py` in un processo a parte: `core` senza estensioni,
`all` con quelle di `pachimud.yaml.example`. Cambiare di proposito un registro vuol dire rifare la fotografia:
`uv run python -I tests/registry_snapshot.py <core|all> | gzip -9n > tests/data/registries_<core|all>.json.gz`."""

import gzip
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).parent


def _take(which: str) -> dict[str, Any]:
    """La fotografia di adesso, in un processo pulito."""
    out = subprocess.run([sys.executable, "-I", str(HERE / "registry_snapshot.py"), which], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def _golden(which: str) -> dict[str, Any]:
    """La fotografia di riferimento."""
    with gzip.open(HERE / "data" / f"registries_{which}.json.gz", "rt", encoding="utf-8") as fh:
        return json.load(fh)


@pytest.mark.parametrize("which", ["core", "all"])
def test_registries_are_identical_to_the_snapshot(which: str) -> None:
    """Ogni registro ha le stesse voci nello stesso ordine e con lo stesso modulo d'origine; un'estensione finta registrata in ogni registro
    si toglie con `unregister_module`, `restore` e `isolated` lasciando le stesse tracce di prima (ordine dei comandi, `Base.metadata`)."""
    old, new = _golden(which), _take(which)
    assert sorted(old["state"]) == sorted(new["state"])
    assert [name for name in old["state"] if old["state"][name] != new["state"][name]] == []
    assert old["steps"] == new["steps"]


def test_every_registry_is_a_common_registry_named_after_its_decorator() -> None:
    """I registri della fotografia sono tutti in `REGISTRIES` (piu' gli ascoltatori di eventi): `registries.py` li vede senza elencarli."""
    from registry_snapshot import tables

    from pachimud import registries
    from pachimud.common.registry import REGISTRIES
    from pachimud.weather import events

    registries.snapshot()  # carica comandi e handler di serie
    assert set(REGISTRIES) == {*tables(), "event"}
    assert all(REGISTRIES[name] is table for name, table in tables().items()) and REGISTRIES["event"] is events._listeners
