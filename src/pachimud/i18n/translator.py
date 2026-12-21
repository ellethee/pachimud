"""Traduzione dei messaggi di sistema: cataloghi YAML `<cartella>/<lingua>/**/*.yaml` con chiavi annidate."""

import re
from collections.abc import Iterable
from functools import lru_cache
from logging import getLogger
from pathlib import Path
from typing import Any

import yaml

from pachimud.common.helpers.local_text import localized
from pachimud.config.yaml_loader import YamlLoader
from pachimud.server.colors import is_color_tag

log = getLogger(__name__)
_TAG = re.compile(r"(?<!\{)\{([^{}]+)\}(?!\})")
_VIEWER_FIELDS = re.compile(r"\{(?:me|sexend|my_[a-z_]+)[}:!\[.]")
"""Segnaposto che `Creature.t` riempie con i dati di chi legge (`{me}`, `{sexend}`, `{my_target}`...): un testo che li usa e' diverso
per ogni destinatario, anche della stessa lingua."""
_PREPOSITION = re.compile(r"\b(di|a|da|in|su) \{(\w+)\}", re.IGNORECASE)
_ARTICLE = re.compile(r"((?:\{\w+\})*)(il |lo |la |i |gli |le |l['’])")  # eventuali tag colore, poi l'articolo
_STEMS = {"di": "de", "a": "a", "da": "da", "in": "ne", "su": "su"}
_ENDINGS = {"il ": "l ", "lo ": "llo ", "la ": "lla ", "i ": "i ", "gli ": "gli ", "le ": "lle ", "l'": "ll'", "l’": "ll’"}


@lru_cache(maxsize=8192)
def _escape_color_tags(template: str, names: frozenset[str]) -> str:
    """`template` coi tag colore che non sono fra i parametri `names` raddoppiati (`{{R}}`), pronto per `str.format`. In cache: un
    testo si prepara una volta per insieme di parametri, non a ogni messaggio (i combattimenti ne mandano migliaia al secondo)."""
    return _TAG.sub(lambda m: m.group(0) if m.group(1) in names or not is_color_tag(m.group(1)) else "{{" + m.group(1) + "}}", template)


def _contract(template: str, args: dict[str, Any]) -> str:
    """Preposizioni articolate italiane: «in {container}» con «il cadavere» diventa «nel cadavere». I nomi di mob e oggetti
    portano l'articolo, quindi si guarda il valore di ogni segnaposto che segue una preposizione."""

    def join(match: re.Match[str]) -> str:
        preposition, value = match.group(1), args.get(match.group(2))
        if not isinstance(value, str) or not (article := _ARTICLE.match(value)):
            return match.group(0)
        stem = _STEMS[preposition.lower()]
        if preposition[0].isupper():
            stem = stem.capitalize()
        rest = value[article.end() :]
        return f"{stem}{_ENDINGS[article.group(2)]}{article.group(1)}{rest}".replace("{", "{{").replace("}", "}}")

    return _PREPOSITION.sub(join, template)


def _flatten(data: dict[str, Any], prefix: str = "") -> dict[str, str]:
    """Appiattisce `{a: {b: "x"}}` in `{"a.b": "x"}`."""
    flat: dict[str, str] = {}
    for key, value in data.items():
        full = f"{prefix}{key}"
        if isinstance(value, dict):
            flat.update(_flatten(value, f"{full}."))
        else:
            flat[full] = str(value)
    return flat


class Translator:
    """Risolve una chiave nella lingua richiesta, con fallback sulla lingua predefinita e poi sulla chiave stessa.

    I testi usano i segnaposto di `str.format` (`{nome}`): una graffa letterale si scrive `{{`/`}}`.
    I codici colore (`{R}`, `{x}`, `{123}`, `{orange}`...) si scrivono invece semplici: restano nel testo
    e li risolve `colorize` all'invio, a meno che un parametro abbia lo stesso nome."""

    def __init__(self, catalogs: dict[str, dict[str, str]], default: str):
        self.catalogs = catalogs
        self.default = default
        self._viewer_specific: dict[tuple[str, str | None], bool] = {}

    @classmethod
    def load(cls, locales_dirs: Path | list[Path], default: str) -> "Translator":
        """Carica `<locales_dir>/<lingua>/**/*.yaml`, uniti in un solo catalogo per lingua.

        La cartella e' il prefisso delle chiavi (`commands/explore/look.yaml` con `look.help.usage` diventa
        `commands.explore.look.help.usage`; un file nella radice della lingua non ha prefisso); il nome del file
        serve solo a raggruppare, quindi spostare una chiave da un file all'altro non la cambia.
        Una chiave ripetuta nella stessa lingua e' un errore. Con piu' cartelle (contenuti a strati) le ultime sostituiscono
        le chiavi delle prime; le chiavi ripetute si controllano solo dentro la stessa cartella."""
        dirs = locales_dirs if isinstance(locales_dirs, list) else [locales_dirs]
        catalogs: dict[str, dict[str, str]] = {}
        for locales_dir in dirs:
            cls._load_dir(locales_dir, catalogs)
        if default not in catalogs:
            log.warning("Catalogo della lingua predefinita '%s' non trovato in %s.", default, dirs)
        return cls(catalogs, default)

    @classmethod
    def _load_dir(cls, locales_dir: Path, catalogs: dict[str, dict[str, str]]) -> None:
        """Aggiunge ai `catalogs` i testi di una cartella `locales`, sostituendo le chiavi gia' presenti. Uno strato senza
        cartella `locales` non ha traduzioni da dare."""
        if not locales_dir.is_dir():
            return
        for lang_dir in sorted(p for p in locales_dir.iterdir() if p.is_dir()):
            layer: dict[str, str] = {}
            catalog = catalogs.setdefault(lang_dir.name, {})
            for path in sorted(lang_dir.rglob("*.yaml")):
                prefix = ".".join(path.parent.relative_to(lang_dir).parts)
                with open(path, encoding="utf-8") as file:
                    flat = _flatten(yaml.load(file, Loader=YamlLoader) or {}, f"{prefix}." if prefix else "")  # noqa: S506 - lettore sicuro, rifiuta le chiavi doppie
                if dup := sorted(flat.keys() & layer.keys()):
                    raise ValueError(f"{path}: chiavi gia' definite in {lang_dir.name}: {', '.join(dup)}")
                layer.update(flat)
            catalog.update(layer)

    @property
    def languages(self) -> list[str]:
        """Codici delle lingue disponibili."""
        return sorted(self.catalogs)

    def has(self, key: str) -> bool:
        """True se `key` esiste nel catalogo della lingua predefinita."""
        return key in self.catalogs.get(self.default, {})

    def words(self, key: str) -> frozenset[str]:
        """Le parole di `key` (un elenco separato da spazi in minuscolo) unite fra tutte le lingue: chi scrive un comando puo'
        usare i sinonimi di qualunque lingua, qualunque sia la sua."""
        return frozenset(w for catalog in self.catalogs.values() if (text := catalog.get(key)) for w in text.lower().split())

    def pick(self, area: str, ids: Iterable[str], word: str, *, prefix: bool = False) -> str | None:
        """L'id fra `ids` che `word` indica, leggendo le parole di `words.<area>.<id>`; `None` se nessuno. Prima vale la parola
        intera; con `prefix` basta anche l'inizio, purche' indichi un id solo."""
        word = word.lower()
        table = {i: self.words(f"words.{area}.{i}") for i in ids}
        exact = [i for i, found in table.items() if word in found]
        if exact or not prefix or not word:
            return exact[0] if len(exact) == 1 else None
        starts = [i for i, found in table.items() if any(w.startswith(word) for w in found)]
        return starts[0] if len(starts) == 1 else None

    def viewer_specific(self, key: str, lang: str | None = None) -> bool:
        """True se il testo di `key` in `lang` dipende da chi lo legge oltre che dalla lingua (usa `{sexend}`, `{me}`, `{my_*}`), o
        non si sa (chiave mancante, `skill:<id>.<chiave>`): chi manda un messaggio a una folla lo compone per ognuno. Altrimenti il
        testo e' lo stesso per tutti i destinatari della lingua e si compone una volta (`character/compose.py`)."""
        cached = self._viewer_specific.get((key, lang))
        if cached is not None:
            return cached
        text = None if key.startswith("skill:") else next((t for code in (lang, self.default) if (t := self.catalogs.get(code or "", {}).get(key)) is not None), None)
        if text is None:
            return True  # non in cache: un catalogo aggiunto dopo si vede
        self._viewer_specific[(key, lang)] = result = bool(_VIEWER_FIELDS.search(text))
        return result

    def t(self, key: str, lang: str | None = None, **args: Any) -> str:
        """Testo di `key` in `lang` (o nella lingua predefinita), con `args` nei segnaposto."""
        for code in (lang, self.default):
            text = self.catalogs.get(code or "", {}).get(key)
            if text is not None:
                break
        else:
            log.warning("Chiave di traduzione mancante: %s", key)
            return key
        return self.fill(text, key, code, **args)

    @staticmethod
    def fill(template: str, key: str, lang: str | None, /, **args: Any) -> str:
        """Mette `args` nei segnaposto di `text` (i tag colore senza argomento restano com'e'); `key` e `lang` per il log."""

        args = {k: localized(v, lang) for k, v in args.items()}  # nomi degli oggetti creati dal gioco: nella lingua di chi legge
        template = _escape_color_tags(template, frozenset(args))
        if lang == "it":
            template = _contract(template, args)
        try:
            return template.format(**args)
        except (KeyError, IndexError) as e:
            log.warning("Errore durante il riempimento del template per '%s' (%s): %s", key, lang, e)
            return template
