"""Verbi italiani come alias dei comandi, letti da `definitions/commands/aliases.it.yaml` (F11.12)."""

import pytest

from pachimud.command import discover_commands, layers
from pachimud.command.definitions import PACKAGED
from pachimud.command.layers import apply_command_definitions
from pachimud.command.parser import parse
from pachimud.command.registry import COMMANDS
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.social.actions import register_socials
from pachimud.social.loader import load_socials

SAMPLE = {
    "uccido": "attack", "prendo": "take", "formulo": "cast", "poso": "drop", "lascio": "drop", "chi": "who",
    "dico": "say", "guardo": "look", "metto": "put", "indosso": "wear", "impugno": "wield", "apro": "open",
    "chiudo": "close", "compro": "buy", "vendo": "sell", "fuggo": "flee", "scappo": "flee", "alto": "up",
    "basso": "down", "entro": "enter", "alzo": "stand", "dormo": "sleep", "riposo": "rest", "sveglio": "wake",
    "mangio": "eat", "bevo": "drink", "inventario": "inventory", "equipaggiamento": "equipment", "dai": "give",
    "sussurro": "whisper", "urlo": "shout", "gdico": "gtell", "gchi": "gwho", "gruppo": "group", "seguo": "follow",
    "memorizzo": "memorize", "pratico": "practice", "salvo": "save", "comandi": "commands", "ora": "time",
    "tempo": "weather", "uscite": "exits", "monto": "mount", "smonto": "unmount", "pugnalo": "backstab",
    "calcio": "kick", "soccorro": "rescue", "scocco": "fire", "lancio": "throw", "bacio": "kiss",
    "abbraccio": "hug", "sorrido": "smile", "danzo": "dance", "saluto": "wave", "inchino": "bow", "faccio": "emote",
    "imposto": "set", "condizione": "score", "aiuto": "help", "fine": "quit",
}
"""Alias italiano -> nome del comando inglese atteso."""


def short_names() -> set[str]:
    """I nomi brevi del client (`shortcuts`), dopo `discover_commands`."""
    return {n for _, names in layers._state.short for n in names}



@pytest.fixture(autouse=True)
def _registry() -> None:
    """Comandi e social registrati (gli alias italiani dei social arrivano con `register_socials`)."""
    discover_commands()
    apply_command_definitions([PACKAGED, *CLASSIC_DEFINITIONS])  # i verbi dei comandi di skill (`calcio`, `carico`) stanno nel pacchetto
    register_socials(load_socials([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS]))


def test_alias_italiani_rappresentativi() -> None:
    """Almeno 40 verbi italiani risolvono nel comando inglese atteso, con la lingua del giocatore qualunque."""
    assert len(SAMPLE) >= 40
    for alias, name in SAMPLE.items():
        func, _ = parse(f"{alias} qualcosa")
        assert func is not None and func.name == name, alias
        assert alias in func.aliases, alias  # `help` e `commands` li mostrano


def test_nessuna_collisione() -> None:
    """Nessun alias e' di un altro comando o duplicato, e nessuno e' stato scartato per collisione o abbreviazione."""
    assert layers.SKIPPED == []
    weak = dict(layers._state.weak)
    names = [a for aliases in weak.values() for a in aliases]
    assert len(names) == len(set(names)) > 250
    for target, aliases in weak.items():
        assert target in COMMANDS and COMMANDS[target].name == target, target  # target mai ignorato in silenzio
        for alias in aliases:
            assert COMMANDS[alias] is COMMANDS[target], alias
            owners = {c.name for c in COMMANDS.values() if alias in c.aliases}
            assert owners == {target}, alias


def test_comandi_inglesi_non_oscurati() -> None:
    """Ogni nome e abbreviazione inglese risolve come senza gli alias italiani."""
    italiani = set(layers._applied)
    short = short_names()
    baseline = {k: v for k, v in COMMANDS.items() if k not in italiani}
    for name in baseline:
        for i in range(1, len(name) + 1):
            prefix = name[:i]
            if prefix in short:
                continue  # i nomi brevi italiani (`o`, `a`, `f`...) prendono il posto dell'abbreviazione inglese
            before = baseline.get(prefix) or next((v for k, v in baseline.items() if k.startswith(prefix)), None)
            if before is None or getattr(before, "internal", False):
                continue
            func, _ = parse(prefix)
            assert func is before, prefix


def test_nomi_brevi_del_client() -> None:
    """Tastierino e pulsanti del client grafico: `o a b g inc cond`, `p pre esa gr gd`, `f/fo/for/form/formu/formul`, `stop`."""
    expected = {"o": "west", "a": "up", "b": "down", "g": "look", "inc": "status", "cond": "score", "esa": "examine",
                "p": "take", "pre": "take", "gr": "group", "gd": "gtell", "apri": "open", "chiudi": "close", "visi": "vis",
                "f": "cast", "fo": "cast", "for": "cast", "form": "cast", "formu": "cast", "formul": "cast", "stop": "stop"}
    for alias, name in expected.items():
        func, _ = parse(alias)
        assert func is not None and func.name == name, alias
