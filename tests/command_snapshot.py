"""Fotografia del registro dei comandi, per provare che spostare alias e metadati nei YAML non cambia nulla (F11.12).

Si lancia come script (`python tests/command_snapshot.py core|all`): un processo a parte per ogni fotografia, perche' importare
le estensioni e' irreversibile. Scrive su stdout un JSON con:

- `commands`: per ogni comando registrato nome, alias (nell'ordine), descrizione, gruppo, livello, posizione minima, `waits`, `internal`;
- `order`: le chiavi del registro nell'ordine in cui le vede `parse` (da cui dipendono le abbreviazioni) e il comando di ciascuna;
- `parse`: per ogni nome e ogni sua abbreviazione cosa risolve `parse` (senza livello e con livello 1);
- `groups`: i gruppi nell'ordine in cui li vede `help`, con i comandi di ciascuno (e la descrizione del gruppo);
- `skipped`: gli alias di lingua non registrati per conflitto.

`core`: nessuna estensione; `all`: le estensioni di `pachimud.yaml.example`."""

import importlib
import json
import logging
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def extensions_of_example() -> list[str]:
    """Le estensioni abilitate da `pachimud.yaml.example`."""
    text = (ROOT / "pachimud.yaml.example").read_text(encoding="utf-8")
    match = re.search(r"^extensions:\s*\[([^\]]*)\]", text, re.MULTILINE)
    assert match, "extensions: non trovato in pachimud.yaml.example"
    return [e.strip() for e in match.group(1).split(",") if e.strip()]


def skipped() -> list[list[str]]:
    """Gli alias non registrati per conflitto (il posto della lista e' cambiato con la migrazione ai YAML)."""
    for module in ("pachimud.command.italian", "pachimud.command.layers"):
        try:
            return [list(x) for x in importlib.import_module(module).SKIPPED]
        except (ImportError, AttributeError):
            continue
    raise RuntimeError("SKIPPED non trovato")


def snapshot(extensions: list[str]) -> dict[str, Any]:
    """La fotografia dei comandi registrati come li registra il server (comandi, estensioni, social)."""
    logging.disable(logging.CRITICAL)
    from pachimud.command import discover_commands
    from pachimud.command.definitions import PACKAGED
    from pachimud.command.layers import apply_command_definitions
    from pachimud.command.parser import parse
    from pachimud.command.registry import COMMANDS, GROUPS
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.extensions import load_extensions
    from pachimud.social.actions import register_socials
    from pachimud.social.loader import load_socials

    discover_commands()
    load_extensions(extensions)
    paths = [getattr(importlib.import_module(e), "definitions_path", None) for e in extensions]
    apply_command_definitions([PACKAGED, *(Path(x) for x in paths if x is not None)])  # alias e posizioni delle estensioni, come il server
    register_socials(load_socials([PACKAGED_DEFINITIONS, *(Path(x) for x in paths if x is not None)]))
    commands: dict[str, Any] = {}
    for cmd in COMMANDS.values():
        position = getattr(cmd, "min_position", None)
        commands[cmd.name] = {
            "aliases": list(cmd.aliases), "description": cmd.description, "group": cmd.group, "min_level": cmd.min_level,
            "min_position": position.name if position is not None else None, "waits": cmd.waits, "internal": cmd.internal,
        }
    names = {n for n in COMMANDS} | {a for c in commands.values() for a in c["aliases"]}
    prefixes = {name[:i] for name in names for i in range(1, len(name) + 1)}

    def resolved(word: str, level: int | None) -> str:
        func, _ = parse(word, level)
        return func.name if func is not None else ""

    return {
        "commands": dict(sorted(commands.items())),
        "order": [[k, v.name] for k, v in COMMANDS.items()],
        "parse": {p: [resolved(p, None), resolved(p, 1)] for p in sorted(prefixes)},
        "groups": [[g, d, [c.name for c in cmds]] for g, (d, cmds) in GROUPS.items()],
        "skipped": skipped(),
    }


if __name__ == "__main__":
    which = sys.argv[1]
    json.dump(snapshot(extensions_of_example() if which == "all" else []), sys.stdout, ensure_ascii=False, sort_keys=True, indent=0)
