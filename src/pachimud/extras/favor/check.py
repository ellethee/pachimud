"""Controlli di `pachimud validate` sulle divinita' (`deities*.yaml`, `docs/favori.md`).

Codici: `deity-duplicate` (errore, identificatore gia' usato), `deity-mob-missing` (errore, un nemico o alleato non esiste),
`deity-type-unknown` (errore, tipo di oggetto gradito inesistente), `deity-gift-duplicate` (errore, due doni con la stessa soglia)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pachimud.content.validate import Report


def object_types() -> set[str]:
    """I tipi di oggetto del motore (i `object_type` dei prototipi), per `liked`."""
    import typing

    from pachimud.object.schema.loader_object import ObjectProto  # in funzione: rompe un ciclo di import

    found: set[str] = set()
    for model in typing.get_args(typing.get_args(ObjectProto)[0]):
        annotation = model.model_fields["object_type"].annotation
        found |= set(typing.get_args(annotation)) or {annotation}
    return found


def check_deities(report: "Report", files: list[tuple[Any, Path, Any]], mobs: Any, objects: Any, rooms: Any) -> None:
    """Valida i `deities*.yaml` gia' letti contro i mob del contenuto."""
    from pachimud.content.validate import ERROR, yaml_line  # in funzione: rompe un ciclo di import

    seen: dict[str, Path] = {}
    types = object_types()
    for data, file, _zone in files:
        for i, deity in enumerate(data.deities):
            where, at = f"divinita' '{deity.id}'", lambda *key, i=i: yaml_line(file, ("deities", i, *key))  # noqa: E731
            if deity.id in seen:
                report.add(ERROR, "deity-duplicate", f"{where}: identificatore gia' usato in {seen[deity.id]}", file, at("id"))
            seen[deity.id] = file
            for vnum in (*deity.enemies, *deity.allies):
                if vnum not in mobs:
                    report.add(ERROR, "deity-mob-missing", f"{where}: il mob {vnum} non esiste", file, at("enemies"))
            for kind in deity.liked:
                if kind not in types:
                    report.add(ERROR, "deity-type-unknown", f"{where}: il tipo di oggetto '{kind}' non esiste", file, at("liked"))
            thresholds = [g.favor for g in deity.gifts]
            if len(thresholds) != len(set(thresholds)):
                report.add(ERROR, "deity-gift-duplicate", f"{where}: due doni con la stessa soglia", file, at("gifts"))
