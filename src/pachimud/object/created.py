"""Gli oggetti che crea il gioco (cadaveri, monete, resti, il fungo di `create food`...): prototipo e testi stanno in
`definitions/tables/created_objects.yaml`, uno strato di contenuti li puo' cambiare (anche dando loro `spec:` o `scripts:`).

Hanno vnum **negativi**, fuori dallo spazio delle zone: un mondo puo' usare qualunque vnum senza che un suo oggetto venga scambiato
per uno di questi."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, TypeAdapter, model_validator

from pachimud.common.helpers.local_text import LocalText
from pachimud.config import tables
from pachimud.object.schema.loader_object import ObjectProto

VNUMS = {"money": -1, "corpse": -10, "mushroom": -11, "berry": -12, "light_ball": -20, "scrap": -30, "portal": -31,
         "recall_scroll": -32, "letter": -33}
"""Id dell'oggetto nella tabella -> vnum dell'istanza, quello che finisce nei salvataggi."""
KEYS = {vnum: key for key, vnum in VNUMS.items()}
LEGACY = {0: "money", 10: "corpse", 11: "mushroom", 12: "berry", 20: "light_ball", 30: "scrap", 31: "portal", 32: "recall_scroll", 33: "letter"}
"""I vnum che questi oggetti avevano fino alla 0.1.4: servono solo a leggere i salvataggi di allora."""

_PROTO: TypeAdapter[ObjectProto] = TypeAdapter(ObjectProto)


class CreatedExtra(BaseModel):
    """Una extra description di un oggetto creato, con il testo per lingua."""

    model_config = ConfigDict(extra="forbid")

    keywords: str
    text: dict[str, str]


class CreatedObject(BaseModel):
    """Un oggetto creato dal gioco: i campi del prototipo in `proto`, i testi per lingua a parte. Nei testi valgono i segnaposto
    `{name}` (il morto, l'oggetto distrutto), `{amount}` (le monete) e `{room}` (dove porta il portale)."""

    model_config = ConfigDict(extra="forbid")

    proto: dict[str, Any]
    short: dict[str, str]
    long: dict[str, str]
    short_one: dict[str, str] = {}
    """`short` quando `amount` e' 1 (una moneta sola)."""
    long_one: dict[str, str] = {}
    extra: list[CreatedExtra] = []

    @model_validator(mode="after")
    def _check_proto(self) -> CreatedObject:
        """`proto` e' un prototipo di oggetto valido."""
        _PROTO.validate_python({**self.proto, "vnum": 0, "short_description": "-", "long_description": "-"})
        return self


class CreatedObjectsFile(BaseModel):
    """`tables/created_objects.yaml`."""

    model_config = ConfigDict(extra="forbid")

    objects: dict[str, CreatedObject]


ENTRIES: dict[str, CreatedObject] = {}


def _install(table: CreatedObjectsFile) -> None:
    """Mette in `ENTRIES` il catalogo fuso dagli strati."""
    ENTRIES.clear()
    ENTRIES.update(table.objects)


tables.register("created_objects", CreatedObjectsFile, _install)


def proto(key: str, **changes: Any) -> ObjectProto:
    """Il prototipo dell'oggetto `key`, con i campi `changes` al posto di quelli della tabella."""
    entry = ENTRIES[key]
    data = {**entry.proto, "vnum": VNUMS[key], **changes,
            "short_description": LocalText(entry.short), "long_description": LocalText(entry.long)}
    return _PROTO.validate_python(data)


def _fill(templates: Mapping[str, str], state: Mapping[str, Any]) -> LocalText:
    """I testi di `templates` con i segnaposto presi dallo stato dell'istanza."""
    of = state.get("of", "")  # una stringa, o le traduzioni se e' a sua volta un oggetto creato
    texts = {}
    for lang, template in templates.items():
        name = of.get(lang) or next(iter(of.values()), "") if isinstance(of, Mapping) else of
        text = template.replace("{name}", str(name))
        texts[lang] = text.replace("{amount}", str(state.get("gold", ""))).replace("{room}", str(state.get("room", "")))
    return LocalText(texts)


def text(vnum: int, field: str, state: Mapping[str, Any]) -> LocalText | None:
    """`short` o `long` dell'oggetto creato `vnum` con lo stato `state`; `None` se il vnum non e' di un oggetto creato."""
    entry = ENTRIES.get(KEYS.get(vnum, ""))
    if entry is None:
        return None
    templates: dict[str, str] = getattr(entry, field)
    if state.get("gold") == 1:
        templates = {**templates, **getattr(entry, f"{field}_one")}
    return _fill(templates, state)


def extras(vnum: int, state: Mapping[str, Any]) -> list[tuple[str, LocalText]]:
    """Le extra description dell'oggetto creato `vnum`: `(parole chiave, testo)`."""
    entry = ENTRIES.get(KEYS.get(vnum, ""))
    return [(e.keywords, _fill(e.text, state)) for e in entry.extra] if entry else []


def saved_key(data: Mapping[str, Any], new_instance: Callable[[int], Any]) -> str | None:
    """L'oggetto creato a cui si riferisce la voce salvata `data`, o `None` se e' un oggetto delle zone.

    Un salvataggio di oggi ha il vnum negativo. In uno fino alla 0.1.4 il vnum puo' anche essere di un oggetto del mondo: monete,
    cadaveri e resti si riconoscono da cio' che salvavano, per gli altri vince il prototipo di zona se esiste."""
    vnum = data["vnum"]
    if vnum in KEYS:
        return KEYS[vnum]
    key = LEGACY.get(vnum)
    if key is None:
        return None
    overrides, state = data.get("overrides") or {}, data.get("state") or {}
    if (key == "money" and "gold" in state
            or key == "corpse" and str(overrides.get("keywords", "")).startswith("cadavere corpse")
            or key == "scrap" and str(overrides.get("short_description", "")).startswith("i pezzi di ")):
        return key
    try:
        new_instance(vnum)
    except ValueError:
        return key
    return None
