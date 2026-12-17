"""Catalogo delle `spec_proc`, per `pachimud validate`, `pachimud json-schema`
(`specs.json`, la lista di scelta dell'editor) e il campo `spec:` di mob, oggetti e stanze.

I dati stanno in `definitions/tables/specs.yaml`, a strati (`config/tables.py`). Ogni nome e' in snake_case (es. `guardia_cittadina`).
Una spec e':
- `implemented`: ha dei `triggers:` nel catalogo (solo i mob) o una funzione registrata da un'estensione (`@mob_special`...), o
  `implemented: true` nel catalogo;
- `alias`: il suo comportamento esiste gia' in un campo del prototipo (`requires`: `shop`, `postmaster`...; `breath`): il nome e'
  accettato e `validate` controlla che il campo ci sia (`spec-field-missing`);
- `inert`: nome riservato, accettato ma senza effetto (il comportamento non e' derivabile dalle fonti): `validate --strict` lo segnala
  come `spec-inert`."""

from __future__ import annotations

import difflib
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from pachimud.config import tables
from pachimud.spec.registry import handler
from pachimud.spec.registry import names
from pachimud.trigger.schema import Trigger

KINDS = ("mob", "object", "room")


@dataclass(frozen=True)
class SpecInfo:
    """Una spec: tipo (`mob`, `object`, `room`), nome, stato e descrizioni."""

    kind: str
    name: str
    status: str
    requires: tuple[str, ...]
    it: str
    en: str

    def to_dict(self) -> dict[str, Any]:
        """La spec come dizionario (per `specs.json`)."""
        return {"name": self.name, "status": self.status, "requires": list(self.requires),
                "description": {"it": self.it, "en": self.en}}


class SpecEntry(BaseModel):
    """Una voce di `tables/specs.yaml`. Tutti i campi hanno un default: uno strato dopo ne scrive solo alcuni."""

    implemented: bool = False
    """Il pacchetto la esegue (gli handler registrati da un'estensione contano comunque, vedi `status`)."""
    requires: list[str] = Field(default_factory=list)
    """Alias di un campo del prototipo: ne basta uno (`campo` non vuoto, `flag:X`, `type:X` l'`object_type`)."""
    breath: str | None = None
    """Alias di `breath: [<soffio>]` del mob (se non ne ha)."""
    description: dict[str, str] = Field(default_factory=dict)
    """La descrizione per lingua (`it`, `en`...), per l'editor e `specs.json`."""


class MobSpecEntry(SpecEntry):
    """Una spec dei mob: puo' essere fatta di soli trigger."""

    triggers: list[Trigger] = Field(default_factory=list)
    """I trigger che riceve ogni mob con questa `spec:`, in aggiunta ai suoi."""


class SpecsFile(BaseModel):
    """`tables/specs.yaml`: le spec per tipo, per nome."""

    mob: dict[str, MobSpecEntry] = Field(default_factory=dict)
    object: dict[str, SpecEntry] = Field(default_factory=dict)
    room: dict[str, SpecEntry] = Field(default_factory=dict)


_CATALOG: dict[str, dict[str, SpecInfo]] = {kind: {} for kind in KINDS}
BREATH_ALIASES: dict[str, str] = {}
"""Le spec `Soffio*` (`breath:` nel catalogo) equivalgono al campo `breath` col soffio indicato: se il mob non ha `breath`, lo prende da qui."""
_MOB_TRIGGERS: dict[str, list[Trigger]] = {}


def _install(table: SpecsFile) -> None:
    """Copia il catalogo letto negli indici del modulo."""
    BREATH_ALIASES.clear()
    _MOB_TRIGGERS.clear()
    _MOB_TRIGGERS.update({name: [t.as_spec() for t in e.triggers] for name, e in table.mob.items() if e.triggers})
    for kind in KINDS:
        entries = getattr(table, kind).items()
        _CATALOG[kind].clear()
        _CATALOG[kind].update({name: SpecInfo(kind, name, "implemented" if e.implemented or getattr(e, "triggers", None) else "alias" if e.requires or e.breath else "inert",
                                              tuple(e.requires), e.description.get("it", ""), e.description.get("en", "")) for name, e in entries})
        BREATH_ALIASES.update({name: e.breath for name, e in entries if kind == "mob" and e.breath})


def mob_triggers(proto: Any) -> list[Trigger]:
    """I trigger di un mob col prototipo `proto`: i suoi, poi quelli della sua `spec:`."""
    return [*proto.triggers, *_MOB_TRIGGERS.get(proto.spec or "", ())]


def catalog(kind: str) -> dict[str, SpecInfo]:
    """Le spec di `kind` per nome (snake_case; da non modificare)."""
    return _CATALOG[kind]


def status(kind: str, name: str) -> str | None:
    """Lo stato di una spec: `implemented` (anche se solo registrata da un'estensione), `alias`, `inert`; `None` se non esiste."""

    info = catalog(kind).get(name)
    if handler(kind, name) is not None:
        return "implemented"
    return info.status if info else None


def suggest(kind: str, name: str) -> str | None:
    """Il nome piu' simile fra le spec di `kind`, per «intendevi X?»."""

    found = difflib.get_close_matches(name, sorted({*catalog(kind), *names(kind)}), n=1, cutoff=0.7)
    return found[0] if found else None


def satisfied(proto: Any, requires: tuple[str, ...]) -> bool:
    """Il prototipo (o l'oggetto) soddisfa uno dei requisiti di un alias (`campo`, `flag:X`, `type:X`)."""
    flags = {str(f).upper().replace("-", "_") for f in getattr(proto, "flags", ())}
    for req in requires:
        if req.startswith("flag:"):
            if req[5:] in flags:
                return True
        elif req.startswith("type:"):
            if str(getattr(proto, "object_type", "")).upper() == req[5:]:
                return True
        elif getattr(proto, req, None):
            return True
    return False


def catalog_dict() -> dict[str, Any]:
    """Il catalogo intero (tre elenchi), per `specs.json`: la lista di scelta dell'editor."""
    return {kind: [info.to_dict() for info in catalog(kind).values()] for kind in KINDS}


tables.register("specs", SpecsFile, _install)
