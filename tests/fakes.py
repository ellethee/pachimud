"""Sostituti per i test: un `NS(...)` che il controllo dei tipi accetta al posto di qualunque oggetto del motore."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any


class NS(SimpleNamespace, Any):
    """`SimpleNamespace` che pyright tratta come `Any`: passa al posto di un `Character`, `Room`, `Player`...

    I test usano il duck typing apposta (basta qualche attributo); senza questo ogni chiamata
    avrebbe bisogno di un `# type: ignore[arg-type]`.
    """


_RACES: dict[str, Any] = {}


def races() -> dict[str, Any]:
    """Le razze per i mondi finti: quelle di serie, piu' alcune che di serie non esistono e servono ai test sulle loro proprieta'."""
    from pachimud.character.race.base_race import BaseRace
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS

    if not _RACES:
        _RACES.update({p.stem: BaseRace.load_from_yaml(p) for root in (PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS) for p in (root / "races").glob("*.yaml")})
        extra = {"demon": ("demon",), "devil": ("demon",), "veggie": ("veggie",), "tree": ("veggie",)}
        _RACES.update({k: BaseRace(race_id=k, kinds=v) for k, v in extra.items()})
        _RACES["fish"] = BaseRace(race_id="fish", kinds=("animal",), aquatic=True)
    return dict(_RACES)


@contextmanager
def command_yaml(extension: Any) -> Iterator[None]:
    """Applica i `definitions/commands/*.yaml` dell'estensione (alias, posizione, attesa) come fa il server; alla fine tornano gli strati di prima."""
    from pathlib import Path

    from pachimud.command import layers

    with layers.trial([layers.PACKAGED, Path(extension.definitions_path)]):
        yield
