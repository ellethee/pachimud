"""Equivalenza del registro dei comandi (F11.12): alias, livello, posizione minima, `waits`, gruppo e risoluzione di ogni nome e
abbreviazione restano quelli fotografati prima di spostare i metadati nei YAML (`definitions/commands/`).

Le fotografie (`tests/data/commands_*.json.gz`) le scrive `tests/command_snapshot.py` in un processo a parte: `core` senza
estensioni, `all` con quelle di `pachimud.yaml.example`. Cambiare di proposito un alias o un livello vuol dire rifare la
fotografia: `uv run python -I tests/command_snapshot.py <core|all> | gzip -9 > tests/data/commands_<core|all>.json.gz`.

Le abilita' d'azione spostate in YAML (`kick`, `bash`, `springleap`, `berserk`) hanno la loro fotografia del comportamento, `tests/data/skill_actions.json.gz`
(`uv run python -I tests/skill_action_snapshot.py | gzip -9n > tests/data/skill_actions.json.gz`)."""

import gzip
import inspect
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).parent


def _take(which: str) -> dict[str, Any]:
    """La fotografia di adesso, in un processo pulito."""
    out = subprocess.run([sys.executable, "-I", str(HERE / "command_snapshot.py"), which], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def _golden(which: str) -> dict[str, Any]:
    """La fotografia di riferimento."""
    with gzip.open(HERE / "data" / f"commands_{which}.json.gz", "rt", encoding="utf-8") as fh:
        return json.load(fh)


def _same_doc(commands: dict[str, Any]) -> dict[str, Any]:
    """Descrizioni normalizzate con `inspect.cleandoc`: Python 3.13+ toglie gia' il rientro alle docstring, 3.12 no."""
    return {k: {**v, "description": inspect.cleandoc(v["description"])} for k, v in commands.items()}


def _differences(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """Le prime differenze fra due mappe (chiave: prima -> dopo), leggibili."""
    keys = [k for k in dict.fromkeys([*old, *new]) if old.get(k) != new.get(k)]
    return [f"{k}: {old.get(k)!r} -> {new.get(k)!r}" for k in keys[:15]] + ([f"... e altre {len(keys) - 15}"] if len(keys) > 15 else [])


@pytest.mark.parametrize("which", ["core", "all"])
def test_registry_is_identical_to_the_snapshot(which: str) -> None:
    """Per ogni comando: nome, alias (in ordine), descrizione, gruppo, livello, posizione minima, `waits`; per ogni nome e abbreviazione
    il comando che `parse` risolve (anche col filtro di livello); l'ordine delle chiavi del registro e dei gruppi; gli alias di lingua scartati."""
    old, new = _golden(which), _take(which)
    assert _differences(_same_doc(old["commands"]), _same_doc(new["commands"])) == []
    assert _differences(dict(map(tuple, old["order"])), dict(map(tuple, new["order"]))) == []  # type: ignore[arg-type]
    assert [k for k, _ in old["order"]] == [k for k, _ in new["order"]]
    assert _differences(old["parse"], new["parse"]) == []
    assert old["groups"] == new["groups"]
    assert old["skipped"] == new["skipped"]


def test_declared_commands_behave_as_before() -> None:
    """Toggle, direzioni, posizioni e testi: stessi messaggi (testi veri in en, it e una lingua senza catalogo), stessi echi alla stanza,
    stessa posizione, preferenze e flag del server, per ogni posizione di partenza e livello (fotografia di `command_behavior_snapshot.py`)."""
    out = subprocess.run([sys.executable, "-I", str(HERE / "command_behavior_snapshot.py")], capture_output=True, text=True, check=True).stdout
    with gzip.open(HERE / "data" / "command_behavior.json.gz", "rt", encoding="utf-8") as fh:
        old = json.load(fh)
    assert _differences(old, json.loads(out)) == []


def test_skill_actions_behave_as_before() -> None:
    """`kick` e `bash` (F11.12 punto 4), `springleap` e `berserk` (F12.1), da Python a YAML: per ogni lingua, scenario (bersaglio, posizioni,
    cavalcature, folla, taglia, stanza pacifica, classi, morte, furia gia' attiva), tiro forzato e percentuale imparata, gli stessi testi a chi
    agisce, alla vittima e a chi guarda, gli stessi punti ferita, posizioni, attese, combattimenti, apprendimento, mana ed effetti (fotografia di `skill_action_snapshot.py`, presa prima della migrazione)."""
    out = subprocess.run([sys.executable, "-I", str(HERE / "skill_action_snapshot.py")], capture_output=True, text=True, check=True).stdout
    with gzip.open(HERE / "data" / "skill_actions.json.gz", "rt", encoding="utf-8") as fh:
        old = json.load(fh)
    assert _differences(old, json.loads(out)) == []
