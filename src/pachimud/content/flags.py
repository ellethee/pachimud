"""Catalogo dei flag validi di stanze, mob, oggetti e uscite (per `pachimud validate`, `pachimud json-schema` e l'editor).

I dati stanno in `definitions/tables/flags.yaml`, a strati (`config/tables.py`): ogni flag ha il nome canonico (maiuscolo, con `_`), gli alias
accettati dai YAML (`STAY-ZONE`...), una descrizione per lingua e l'origine. `implemented: false` segna un
flag valido che il codice non legge (*inerte*: `validate --strict` lo segnala come `flag-inert`). Qui restano il caricatore e l'API."""

from __future__ import annotations

import difflib
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from pachimud.config import tables

KINDS = ("room", "mob", "object_extra", "object_wear", "exit")


@dataclass(frozen=True)
class FlagInfo:
    """Un flag: nome canonico, alias, descrizioni, origine e se il gioco lo legge."""

    name: str
    aliases: tuple[str, ...]
    it: str
    en: str
    origin: str
    implemented: bool

    def to_dict(self) -> dict[str, Any]:
        """Il flag come dizionario (per `flags.json`)."""
        return {"name": self.name, "aliases": list(self.aliases), "description": {"it": self.it, "en": self.en}, "origin": self.origin, "implemented": self.implemented}


class FlagEntry(BaseModel):
    """Una voce di `tables/flags.yaml`. Tutti i campi hanno un default: uno strato dopo ne scrive solo alcuni."""

    aliases: list[str] = Field(default_factory=list)
    """Altri nomi accettati dai YAML (`NOVOLO` per `NO_FLY`)."""
    origin: str = "pachimud"
    """Da dove viene (default: `pachimud`)."""
    description: dict[str, str] = Field(default_factory=dict)
    """La descrizione per lingua (`it`, `en`...), per l'editor e `flags.json`."""
    implemented: bool = True
    """Il gioco lo legge; `false` = valido ma inerte."""
    implies: list[str] = Field(default_factory=list)
    """Solo stanze: altri flag che una stanza con questo ha anche (`SERVICE`: `NO_STEAL`, `PEACEFUL`...)."""


class FlagsFile(BaseModel):
    """`tables/flags.yaml`: i flag per tipo, per nome canonico."""

    room: dict[str, FlagEntry] = Field(default_factory=dict)
    mob: dict[str, FlagEntry] = Field(default_factory=dict)
    object_extra: dict[str, FlagEntry] = Field(default_factory=dict)
    object_wear: dict[str, FlagEntry] = Field(default_factory=dict)
    exit: dict[str, FlagEntry] = Field(default_factory=dict)


_CATALOG: dict[str, dict[str, FlagInfo]] = {kind: {} for kind in KINDS}
ALIASES: dict[str, dict[str, str]] = {kind: {} for kind in KINDS}
"""Per tipo: alias -> nome canonico (aggiornati sul posto a ogni caricamento)."""
ANY_ALIASES: dict[str, str] = {}
"""Gli alias di tutti i tipi -> nome canonico (per il test di un flag di stanza senza sapere il tipo)."""
IMPLIES: dict[str, tuple[str, ...]] = {}
"""I flag di stanza che ne implicano altri (`implies`): nome canonico -> flag implicati."""


def _install(table: FlagsFile) -> None:
    """Copia il catalogo letto negli indici del modulo."""
    ANY_ALIASES.clear()
    IMPLIES.clear()
    IMPLIES.update({normalize(n): tuple(map(normalize, e.implies)) for n, e in table.room.items() if e.implies})
    for kind in KINDS:
        flags = {normalize(n): FlagInfo(normalize(n), tuple(normalize(a) for a in e.aliases), e.description.get("it", ""), e.description.get("en", ""),
                                        e.origin, e.implemented) for n, e in getattr(table, kind).items()}
        _CATALOG[kind].clear()
        _CATALOG[kind].update(flags)
        ALIASES[kind].clear()
        for flag in flags.values():
            for alias in flag.aliases:
                ALIASES[kind].setdefault(alias, flag.name)  # come `lookup`: vince il primo
        ANY_ALIASES.update(ALIASES[kind])


def catalog(kind: str) -> dict[str, FlagInfo]:
    """I flag di `kind` (`room`, `mob`, `object_extra`, `object_wear`, `exit`) per nome canonico (da non modificare)."""
    return _CATALOG[kind]


def normalize(value: str) -> str:
    """Il nome di un flag come lo scrive il codice: maiuscolo, `_` al posto di `-` e degli spazi."""
    return value.strip().upper().replace("-", "_").replace(" ", "_")


def canonical(kind: str, value: str) -> str:
    """Il nome canonico del flag `value` di `kind` (minuscole, `-` e alias valgono lo stesso); se non e' nel catalogo, solo normalizzato."""
    info = lookup(kind, value)
    return info.name if info else normalize(value)


def lookup(kind: str, value: str) -> FlagInfo | None:
    """Il flag di `kind` con questo nome o alias (`None` se non esiste)."""
    wanted, flags = normalize(value), catalog(kind)
    return flags.get(wanted) or flags.get(ALIASES[kind].get(wanted, ""))


def suggest(kind: str, value: str) -> str | None:
    """Il flag di `kind` piu' simile a `value` (per «intendevi X?»), o `None`."""
    names = [n for f in catalog(kind).values() for n in (f.name, *f.aliases)]
    close = difflib.get_close_matches(normalize(value), names, n=1, cutoff=0.6)
    return close[0] if close else None


def catalog_dict() -> dict[str, Any]:
    """Il catalogo intero come dizionario: `{kind: [flag, ...]}` (per `flags.json` e l'editor)."""
    return {kind: [f.to_dict() for f in catalog(kind).values()] for kind in KINDS}


tables.register("flags", FlagsFile, _install)
