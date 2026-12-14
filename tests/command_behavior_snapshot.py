"""Fotografia del comportamento dei comandi che F11.12 dichiara in YAML (toggle, direzioni, posizioni, testi).

Per ogni comando, lingua e posizione di partenza registra cosa vede chi lo scrive (testi veri dei cataloghi, non le chiavi), cosa
vede la stanza, la posizione, le preferenze e i flag del server dopo. Si lancia come script (`python tests/command_behavior_snapshot.py`)
e scrive su stdout un JSON: `tests/data/command_behavior.json.gz` e' quello preso prima della migrazione (rifatto dopo il rifiuto di
`sit|stand|rest|sleep` in combattimento, in sella e da posizioni basse: `... | gzip -9n > tests/data/command_behavior.json.gz`), e il test confronta."""

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

TOGGLES = ("brief", "compact", "nogossip", "noauction", "notell", "deaf", "deafen", "nohassle", "nokill", "noportal", "noastral", "nosummon")
SERVER_FLAGS = ("nokill", "noportal", "noastral", "nosummon")
MOVES = ("north", "south", "east", "west", "up", "down", "n", "s", "e", "w", "u", "d", "nord", "sud", "est", "ovest", "su", "giu")
POSITIONS = ("sit", "stand", "rest", "sleep")
TEXTS = ("news", "credits", "info", "wizlist")
LANGUAGES = ("en", "it", "fr")


class Screen:
    """Il giocatore finto: traduce con i cataloghi veri di serie e ricorda tutto quello che riceve."""

    def __init__(self, translator: Any, language: str) -> None:
        self.translator, self.language, self.lines = translator, language, []

    def t(self, key: str, **kw: Any) -> str:
        """Traduce come il giocatore vero."""
        return self.translator.t(key, self.language, **kw)

    def send_message(self, text: str) -> None:
        """Un messaggio."""
        self.lines.append(text)

    def tell(self, *lines: str) -> None:
        """Piu' righe."""
        self.lines.extend(lines)


def snapshot() -> dict[str, Any]:
    """Il comportamento di adesso."""
    logging.disable(logging.CRITICAL)
    from pachimud.character.character import Character
    from pachimud.character.enums import Position
    from pachimud.command import discover_commands, movement
    from pachimud.command.registry import COMMANDS
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.i18n.translator import Translator

    discover_commands()
    translator = Translator.load([PACKAGED_DEFINITIONS / "locales"], "en")
    moves: list[tuple[str, str]] = []
    movement.move = lambda ch, direction, *a, **k: moves.append((ch.name, direction))  # type: ignore[assignment]
    out: dict[str, Any] = {}

    def person(language: str, level: int, position: Position) -> tuple[Any, Screen, list[Any], Any]:
        echoes: list[Any] = []
        room = NS(vnum=1, is_void=False, characters_present=[], objects_present=[],
                  echo=lambda key, **kw: echoes.append([key, kw.get("player"), getattr(kw.get("actor"), "name", None)]))
        srv = NS(room=lambda vnum: room, cfg=NS(default_language="en", definition_roots=[PACKAGED_DEFINITIONS]), pcs={}, mobs={})
        screen = Screen(translator, language)
        ch = Character(srv=srv, name="Alfa", hit_points_current=10, hit_points_max=10, class_levels={"warrior": level}, player=screen)  # type: ignore[arg-type]
        ch.room = room  # type: ignore[assignment]
        ch.position = position
        return ch, screen, echoes, srv

    def run(name: str, *words: str, language: str = "en", level: int = 1, position: Any = Position.STANDING, times: int = 1) -> dict[str, Any]:
        ch, screen, echoes, srv = person(language, level, position)
        steps = []
        for _ in range(times):
            screen.lines.clear()
            echoes.clear()
            moves.clear()
            result = COMMANDS[name](ch, *words)
            if hasattr(result, "__await__"):
                raise AssertionError(f"{name} e' asincrono")
            steps.append({"lines": list(screen.lines), "echoes": list(echoes), "moves": list(moves),
                          "position": ch.position.name, "prefs": list(ch.preferences),
                          "server": {f: getattr(srv, f, None) for f in SERVER_FLAGS}})
        return {"steps": steps}

    for lang in LANGUAGES:
        for name in TOGGLES:
            out[f"toggle/{lang}/{name}/twice"] = run(name, language=lang, level=60, times=2)
            out[f"toggle/{lang}/{name}/with-word"] = run(name, "xyz", language=lang, level=60)
            out[f"toggle/{lang}/{name}/mortal-50"] = run(name, language=lang, level=50)
        for name in TEXTS:
            out[f"text/{lang}/{name}"] = run(name, language=lang)
    for name in TOGGLES:
        for position in Position:
            out[f"toggle-position/{name}/{position.name}"] = run(name, level=60, position=position)
    for name in MOVES:
        for position in Position:
            out[f"move/{name}/{position.name}"] = run(name, position=position)
    for name in TEXTS:
        for position in Position:
            out[f"text-position/{name}/{position.name}"] = run(name, position=position)
    for lang in LANGUAGES:
        for name in POSITIONS:
            for position in Position:
                out[f"position/{lang}/{name}/{position.name}"] = run(name, language=lang, position=position, times=2)
    out["position/with-words"] = run("sit", "now", "please")
    out["move/with-words"] = run("north", "now")
    return out


if __name__ == "__main__":
    json.dump(snapshot(), sys.stdout, ensure_ascii=False, sort_keys=True, indent=0)
    sys.stdout.write("\n")
    assert Path(__file__).exists()
