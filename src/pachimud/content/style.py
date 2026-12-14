"""Lint di stile dei testi di stanze, mob e oggetti (avvisi `style-*` di `pachimud validate`).

Le regole riguardano titolo e descrizione delle stanze, mob, oggetti
p. 34-35), con soglie e parole configurabili (`validate.style`, vedi `options.py`). Sono consigli di scrittura: non bloccano nulla.
"""

from __future__ import annotations

import math
import re
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .options import StyleOptions

if TYPE_CHECKING:
    from .validate import Report

WARNING = "warning"
Store = dict[int, Any]
"""vnum -> (zona, file, indice, prototipo), come costruito da `_check_zones`."""


def _plain(text: str) -> str:
    """Il testo in minuscolo senza accenti (`Jørgen` -> `jorgen`), per confrontare nomi e parole chiave."""
    text = text.lower().replace("ø", "o").replace("æ", "ae")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _words(text: str) -> list[str]:
    """Le parole di `text` (lettere e cifre), normalizzate."""
    return re.findall(r"\w+", _plain(text))


def check_style(report: Report, rooms: Store, mobs: Store, objects: Store, options: StyleOptions) -> None:
    """Applica il lint di stile ai contenuti delle zone che si caricano (le zone di soli prototipi sono escluse)."""
    if not options.enabled:
        return
    for _vnum, (zone, file, i, room) in rooms.items():
        if not zone.prototypes_only:
            _room(report, file, i, room, options)
    for _vnum, (zone, file, i, mob) in mobs.items():
        if not zone.prototypes_only:
            _mob(report, file, i, mob, options)
    for _vnum, (zone, file, i, obj) in objects.items():
        if not zone.prototypes_only:
            _object(report, file, i, obj, options)


def _line(file: Path, kind: str, i: int, key: str) -> int | None:
    """La riga di `key` della voce `i` del file."""
    from .validate import yaml_line  # in funzione: rompe un ciclo di import

    return yaml_line(file, (kind, i, key))


def _room(report: Report, file: Path, i: int, room: Any, o: StyleOptions) -> None:
    """Titolo e descrizione di una stanza."""
    where = f"stanza {room.vnum}"
    name = room.name.strip()
    if len(name) > o.room_name_max:
        report.add(WARNING, "style-room-name", f"{where}: il titolo ha {len(name)} caratteri, il massimo e' {o.room_name_max}", file, _line(file, "rooms", i, "name"))
    elif name.endswith(".") or name[:1].islower():
        why = "non deve finire con un punto" if name.endswith(".") else "deve iniziare con la maiuscola"
        report.add(WARNING, "style-room-name", f"{where}: il titolo '{name}' {why}", file, _line(file, "rooms", i, "name"))
    text = room.description.strip("\n")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    count = sum(max(1, math.ceil(len(ln.rstrip()) / o.description_width)) for ln in lines)
    if count < o.description_min_lines or count > o.description_max_lines:
        report.add(
            WARNING, "style-room-description",
            f"{where}: la descrizione e' di {count} {"riga" if count == 1 else "righe"} da {o.description_width} colonne, devono essere {o.description_min_lines}-{o.description_max_lines}",
            file, _line(file, "rooms", i, "description"),
        )  # fmt: skip
    elif any(len(ln.rstrip()) > o.description_width for ln in lines):
        report.add(WARNING, "style-room-description", f"{where}: una riga della descrizione supera le {o.description_width} colonne", file, _line(file, "rooms", i, "description"))
    forbidden = sorted({w for w in _words(f"{room.name} {room.description}") if w in {_plain(t) for t in o.time_words}})
    if forbidden:
        report.add(WARNING, "style-time-word", f"{where}: la stanza non cambia col tempo, evita {', '.join(forbidden)}", file, _line(file, "rooms", i, "description"))


def _short_and_long(report: Report, file: Path, kind: str, i: int, label: str, item: Any, o: StyleOptions, proper: bool) -> None:
    """Descrizione corta e lunga di un mob o di un oggetto (`proper`: la corta puo' iniziare con un nome proprio)."""
    short, long_ = item.short_description.strip(), item.long_description.strip()
    keywords = set(_words(item.keywords))
    first = (_words(short) or [""])[0]
    if len(short) > o.short_max:
        report.add(WARNING, "style-short", f"{label}: la descrizione corta ha {len(short)} caratteri, il massimo e' {o.short_max}", file, _line(file, kind, i, "short_description"))
    elif short.endswith("."):
        report.add(WARNING, "style-short", f"{label}: la descrizione corta '{short}' non deve finire con un punto", file, _line(file, kind, i, "short_description"))
    elif short[:1].isupper() and not (proper and first in keywords):
        report.add(WARNING, "style-short", f"{label}: la descrizione corta '{short}' deve iniziare in minuscolo (un nome proprio va anche nelle parole chiave)", file, _line(file, kind, i, "short_description"))
    problems = []
    if len(long_) > o.long_max:
        problems.append(f"ha {len(long_)} caratteri, il massimo e' {o.long_max}")
    if long_[:1].islower():
        problems.append("deve iniziare in maiuscolo")
    if not long_.endswith("."):
        problems.append("deve finire con il punto")
    if keywords and not keywords & set(_words(long_)):
        problems.append("dovrebbe contenere almeno una parola chiave")
    if problems:
        report.add(WARNING, "style-long", f"{label}: la descrizione lunga {'; '.join(problems)}", file, _line(file, kind, i, "long_description"))


def _mob(report: Report, file: Path, i: int, mob: Any, o: StyleOptions) -> None:
    """Parole chiave, descrizione corta e lunga di un mob."""
    label = f"mob {mob.vnum}"
    _short_and_long(report, file, "mobs", i, label, mob, o, proper=True)
    words = mob.keywords.split()
    if any(w[:1].isupper() for w in words[1:]):
        report.add(WARNING, "style-mob-keywords", f"{label}: il nome proprio va per primo tra le parole chiave ('{mob.keywords}')", file, _line(file, "mobs", i, "keywords"))


def _object(report: Report, file: Path, i: int, obj: Any, o: StyleOptions) -> None:
    """Descrizione corta e lunga di un oggetto."""
    _short_and_long(report, file, "objects", i, f"oggetto {obj.vnum}", obj, o, proper=True)
