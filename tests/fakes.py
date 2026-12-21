"""Sostituti per i test: un `NS(...)` che il controllo dei tipi accetta al posto di qualunque oggetto del motore."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from typing import Any


@lru_cache(maxsize=1)
def words_i18n() -> Any:
    """Un traduttore vero (nucleo, `invasion`, `clan`) per i comandi che leggono i sinonimi `words.*` dai cataloghi."""
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.i18n import Translator

    extras = PACKAGED_DEFINITIONS.parent / "extras"
    return Translator.load([PACKAGED_DEFINITIONS / "locales", extras / "invasion/definitions/locales", extras / "clan/definitions/locales"], "it")


class NS(SimpleNamespace, Any):
    """`SimpleNamespace` che pyright tratta come `Any`: passa al posto di un `Character`, `Room`, `Player`...

    I test usano il duck typing apposta (basta qualche attributo); senza questo ogni chiamata
    avrebbe bisogno di un `# type: ignore[arg-type]`.
    """


def stock_class_files() -> dict[str, Path]:
    """Le classi di serie (nucleo e pacchetto classic) per id: id -> file."""
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.packs.classic import definitions_path

    return {p.stem: p for root in (PACKAGED_DEFINITIONS, definitions_path) for p in sorted((root / "classes").glob("*.yaml"))}


@lru_cache(maxsize=1)
def stock_skills() -> dict[str, Any]:
    """Le abilita' del pacchetto classic per id (LoaderSkill), lette una volta: i comandi ne leggono i `params`."""
    from pachimud.config.loader import load_yaml
    from pachimud.packs.classic import definitions_path
    from pachimud.skill.schema.loader_skill import LoaderSkill

    return {p.stem: LoaderSkill.model_validate(load_yaml(p, dict)) for p in sorted((definitions_path / "skills").glob("*.yaml"))}


def stock_race_data(race_id: str) -> dict[str, Any]:
    """I dati di una razza di serie: il file del nucleo con sopra quello del pacchetto classic (come `extends`, un campo scritto sostituisce)."""
    from pachimud.config.loader import load_yaml
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.packs.classic import definitions_path

    data: dict[str, Any] = {}
    for root in (PACKAGED_DEFINITIONS, definitions_path):
        if (path := root / "races" / f"{race_id}.yaml").is_file():
            data.update({k: v for k, v in load_yaml(path, dict).items() if k != "extends"})
    return data


_RACES: dict[str, Any] = {}


def races() -> dict[str, Any]:
    """Le razze per i mondi finti: quelle di serie, piu' alcune che di serie non esistono e servono ai test sulle loro proprieta'."""
    from pachimud.character.race.base_race import BaseRace
    from pachimud.character.race.schema.loader_race import LoaderRace
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS

    if not _RACES:
        ids = {p.stem for root in (PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS) for p in (root / "races").glob("*.yaml")}
        _RACES.update({rid: BaseRace.from_loader(LoaderRace.model_validate(stock_race_data(rid))) for rid in sorted(ids)})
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
