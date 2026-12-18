"""Alias e metadati dei comandi nei YAML di `definitions/commands/` (a strati, come tutte le definizioni).

Ogni file ha la forma `commands: {<nome>: {<campi>}}`. Per un comando che esiste (scritto in Python con `@command`) i campi
**sovrascrivono** quelli del decoratore, che resta il valore di default; con `type:` la voce **dichiara** un comando senza Python
(`command/declared.py`).

Questo modulo non conosce il registro dei comandi: legge i file, li fonde e calcola i valori. Chi li applica e' `command/layers.py`;
il decoratore (`registry.command`) usa solo lo strato di serie, perche' alla sua esecuzione le altre cartelle non sono ancora note."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from functools import lru_cache
from logging import getLogger
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, ValidationError, model_validator

from pachimud.character.enums import Position, PositionName
from pachimud.config.loader import YamlLoader

log = getLogger(__name__)

PACKAGED = Path(__file__).resolve().parent.parent / "definitions"
"""Lo strato di serie (lo stesso di `config.paths.PACKAGED_DEFINITIONS`, qui senza importare la configurazione)."""
SUBDIR = "commands"
"""La cartella dei file, dentro ogni strato di contenuti."""
KINDS = ("toggle", "move", "position", "text", "skill")
"""I tipi di comando che si dichiarano in YAML."""
DIRECTIONS = ("north", "south", "east", "west", "up", "down")
KIND_FIELDS = ("type", "flag", "scope", "messages", "refuse_args", "direction", "position", "text", "skill")
"""I campi che fanno il comando dichiarato; se cambiano il comando si ricostruisce, gli altri (alias, livello...) sono metadati."""
MESSAGE_KEYS: dict[str, tuple[str, ...]] = {"toggle": ("on", "off"), "position": ("already", "to_me", "to_room")}
"""Le chiavi di `messages` che ogni tipo vuole (valori: chiavi dei cataloghi di traduzione)."""
OPTIONAL_MESSAGE_KEYS: dict[str, tuple[str, ...]] = {"position": ("fighting",)}
"""Quelle che un tipo accetta in piu'."""


class CommandEntry(BaseModel):
    """Una voce di `commands:`: i metadati di un comando e, con `type`, il comando stesso. Tutti i campi sono facoltativi: manca = non
    cambia il valore del decoratore. Le chiavi `+aliases`/`-aliases` (e `+shortcuts`...) aggiungono o tolgono elementi."""

    type: Literal["toggle", "move", "position", "text", "skill"] | None = None
    """Dichiara un comando senza Python: `toggle` (accende/spegne un flag), `move` (una direzione), `position` (sit, stand...), `text` (un testo lungo),
    `skill` (l'azione di una skill: `action:` nel suo YAML, `skill/actions.py`)."""
    aliases: list[str] | None = None
    """Altri nomi del comando, sempre registrati (sostituiscono quelli del decoratore)."""
    lang_aliases: dict[str, list[str]] | None = None
    """Nomi per lingua (`it: [alto]`): sono sempre tutti attivi, ma non rubano mai un nome o l'abbreviazione di un comando esistente."""
    shortcuts: list[str] | None = None
    """Nomi brevi (`o`, `f`): valgono anche se sono l'abbreviazione di un altro comando, ma non il nome intero di uno."""
    min_level: int | None = Field(default=None, ge=0, le=100)
    """Livello minimo (in una qualsiasi classe)."""
    min_position: PositionName | None = None
    """Posizione minima per usarlo (come la tabella dei comandi)."""
    waits: bool | None = None
    """Non si usa finche' dura l'attesa dopo un'azione di combattimento."""
    internal: bool | None = None
    """Comando interno: non si elenca e non si raggiunge con le abbreviazioni."""
    description: str | None = None
    """Descrizione breve (default: la docstring della funzione)."""
    group: str | None = None
    """Gruppo del comando (default: `GROUP` del modulo); obbligatorio per i comandi dichiarati."""
    group_description: str | None = None
    """Descrizione del gruppo, se il gruppo e' nuovo."""
    category: int | None = Field(default=None, ge=1, le=13)
    """La categoria di `comandi` (1-13, `command/catalog.py`); senza, quella del nome o del gruppo."""
    # --- solo con `type` ---
    before: str | None = None
    """Dove sta nel registro: subito prima di questo comando. Le abbreviazioni scelgono il primo comando che combacia, quindi un comando
    dichiarato sta dove stava il Python che sostituisce (senza `before` va in coda ai comandi in Python)."""
    flag: str | None = None
    """`toggle`: il flag (una preferenza del personaggio, o l'attributo del server con `scope: server`)."""
    scope: Literal["player", "server"] | None = None
    """`toggle`: `player` (default, preferenza del personaggio) o `server` (attributo del server, es. `nokill`)."""
    messages: dict[str, str] | None = None
    """`toggle`: `on`, `off`; `position`: `already`, `to_me`, `to_room` (chiavi dei cataloghi)."""
    refuse_args: str | None = None
    """`toggle`: se si scrive un argomento il comando non fa nulla e mostra questa chiave."""
    direction: Literal["north", "south", "east", "west", "up", "down", "northeast", "northwest", "southeast", "southwest"] | None = None
    """`move`: la direzione."""
    position: PositionName | None = None
    """`position`: la posizione che il comando fa assumere."""
    text: str | None = None
    """`text`: il nome del file in `texts/<nome>.<lingua>.txt` (default: il nome del comando)."""
    skill: str | None = None
    """`skill`: l'id della skill che ha `action:` (il bersaglio e' la parola dopo il comando o chi combatte con chi lo scrive)."""

    @model_validator(mode="after")
    def _kind_fields(self) -> "CommandEntry":
        """Un comando dichiarato porta i campi del suo tipo."""
        if self.type is None:
            return self
        missing = {"toggle": ["flag", "messages"], "move": ["direction"], "position": ["position", "messages"], "text": [], "skill": ["skill"]}[self.type]
        absent = [f for f in missing if getattr(self, f) is None]
        if absent:
            raise ValueError(f"un comando '{self.type}' vuole {', '.join(absent)}")
        if self.type in MESSAGE_KEYS and set(self.messages or {}) - set(OPTIONAL_MESSAGE_KEYS.get(self.type, ())) != set(MESSAGE_KEYS[self.type]):
            raise ValueError(f"messages di un '{self.type}' vuole esattamente {', '.join(MESSAGE_KEYS[self.type])}")
        return self


class CommandsFile(BaseModel):
    """Un file di `definitions/commands/`."""

    commands: dict[str, CommandEntry] = Field(default_factory=dict)


@dataclass(frozen=True)
class Meta:
    """I valori di un comando che i YAML possono cambiare."""

    aliases: tuple[str, ...] = ()
    min_level: int = 0
    min_position: Position | None = None
    waits: bool = False
    internal: bool = False
    description: str = ""
    group: str = ""
    group_description: str = ""
    category: int = 0
    """0: la categoria dice il nome o il gruppo (`command/catalog.py`)."""


Entry = tuple[Path, str, dict[str, Any]]
"""Una voce letta: il file, il nome del comando, i campi come scritti."""


def fold_list(current: Iterable[str], entry: Mapping[str, Any], key: str) -> list[str]:
    """`key` sostituisce la lista, poi `+key` aggiunge gli elementi che mancano e `-key` toglie quelli indicati."""
    result = [str(x) for x in entry[key]] if key in entry else list(current)
    for extra in (entry.get(f"+{key}") or []):
        if str(extra) not in result:
            result.append(str(extra))
    removed = {str(x) for x in entry.get(f"-{key}") or []}
    return [x for x in result if x not in removed]


def fold_names(entries: Iterable[Mapping[str, Any]], key: str, start: Iterable[str] = ()) -> list[str]:
    """La lista `key` (`aliases`, `shortcuts`) dopo tutte le voci, in ordine."""
    names = list(start)
    for entry in entries:
        names = fold_list(names, entry, key)
    return names


def fold_meta(base: Meta, entries: Iterable[Mapping[str, Any]]) -> Meta:
    """`base` (i valori del decoratore) con sopra le voci in ordine: l'ultima che nomina un campo vince. Un valore non valido si
    ignora e si logga (`validate` lo segnala con file e riga)."""
    entries = list(entries)
    meta = replace(base, aliases=tuple(fold_names(entries, "aliases", base.aliases)))
    for entry in entries:
        for key in ("min_level", "waits", "internal", "description", "group", "group_description", "category"):
            if key in entry and entry[key] is not None:
                meta = replace(meta, **{key: entry[key]})
        if "min_position" in entry:
            try:
                meta = replace(meta, min_position=None if entry["min_position"] is None else Position[str(entry["min_position"]).upper()])
            except KeyError:
                log.warning("min_position '%s' sconosciuto: ignorato", entry["min_position"])
    return meta


def fold_langs(entries: Iterable[Mapping[str, Any]]) -> dict[str, list[str]]:
    """I nomi per lingua di un comando, fondendo le voci (anche qui `+it` aggiunge e `-it` toglie)."""
    langs: dict[str, list[str]] = {}
    for entry in entries:
        given = entry.get("lang_aliases") or {}
        for lang in dict.fromkeys(k.lstrip("+-") for k in given):
            langs[lang] = fold_list(langs.get(lang, []), {k: v for k, v in given.items() if k.lstrip("+-") == lang}, lang)
    return langs


def fold_kind(entries: Iterable[Mapping[str, Any]]) -> dict[str, Any] | None:
    """I campi di tipo del comando dichiarato fondendo le voci (`messages` campo per campo), o `None` se nessuna voce ha `type`."""
    spec: dict[str, Any] = {}
    for entry in entries:
        for key, value in entry.items():
            if key == "messages" and isinstance(value, dict):
                spec["messages"] = {**spec.get("messages", {}), **value}
            elif key in CommandEntry.model_fields and value is not None:
                spec[key] = value
    return spec if spec.get("type") else None


def fix_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """YAML 1.1 legge `on` e `off` come booleani, anche come chiavi (`messages: {on: ..., off: ...}`): tornano i nomi scritti."""
    if isinstance(messages := entry.get("messages"), dict):
        entry = {**entry, "messages": {("on" if k is True else "off" if k is False else k): v for k, v in messages.items()}}
    return entry


def read_file(path: Path) -> dict[str, dict[str, Any]]:
    """Le voci di un file (`commands:`); solleva se non e' YAML o non ha la forma attesa."""
    data = _parsed(str(path), path.stat().st_mtime_ns)
    if not isinstance(data, dict) or not isinstance(data.get("commands") or {}, dict):
        raise ValueError(f"{path}: atteso `commands:` con una voce per comando")
    commands = data.get("commands") or {}
    if bad := next((k for k, v in commands.items() if not isinstance(v, dict)), None):
        raise ValueError(f"{path}: la voce '{bad}' deve essere un elenco di campi")
    return {str(k): fix_entry(v) for k, v in commands.items()}


@lru_cache(maxsize=256)
def _parsed(path: str, _mtime_ns: int) -> Any:
    """Il YAML di un file in cache per (percorso, data di modifica): `discover_commands` gira a ogni test e a ogni ricarica."""
    return yaml.load(Path(path).read_text(encoding="utf-8"), Loader=YamlLoader) or {}  # noqa: S506 - il lettore e' quello sicuro


def read_entries(roots: Iterable[Path], on_error: Callable[[Path, Exception], None] | None = None) -> list[Entry]:
    """Tutte le voci di `<root>/commands/*.yaml`, strato per strato e file per file in ordine alfabetico. Una voce e' valida se passa lo
    schema `CommandEntry` (`min_level: [1]` no). Con `on_error` un file che non si legge o una voce errata non fermano la lettura (lo
    segnala, la salta e passa oltre: le altre voci del file restano); senza, l'errore sale."""
    found: list[Entry] = []
    for root in roots:
        for path in sorted((root / SUBDIR).glob("*.yaml")):
            try:
                entries = read_file(path)
            except Exception as exc:
                if on_error is None:
                    raise
                on_error(path, exc)
                continue
            for name, entry in entries.items():
                try:
                    CommandEntry.model_validate(entry)
                except ValidationError as exc:
                    detail = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
                    if on_error is None:
                        raise ValueError(f"{path}: commands.{name}: {detail}") from exc
                    on_error(path, ValueError(f"commands.{name}: {detail}"))
                    continue
                found.append((path, name, entry))
    return found


def by_name(entries: Iterable[Entry]) -> dict[str, list[dict[str, Any]]]:
    """Le voci raggruppate per comando, nell'ordine in cui compaiono."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for _path, name, entry in entries:
        grouped.setdefault(name.lower(), []).append(entry)
    return grouped


@lru_cache(maxsize=1)
def packaged_entries() -> dict[str, list[dict[str, Any]]]:
    """Le voci dello strato di serie, per comando: quelle che il decoratore applica al momento della registrazione."""
    return by_name(read_entries([PACKAGED]))


def declared_keys(roots: Iterable[Path]) -> set[str]:
    """Le chiavi dei cataloghi citate dai comandi dichiarati (`messages`, `refuse_args`) e dai controlli delle azioni delle skill (`say`):
    `locale check --unused` e `locale clean` non le devono considerare inutilizzate, anche se nel codice Python non compaiono."""
    keys: set[str] = set()
    roots = list(roots)
    for _path, _name, entry in read_entries(roots, on_error=lambda *_: None):
        if entry.get("type"):
            keys |= {v for v in (entry.get("messages") or {}).values() if isinstance(v, str)}
            if isinstance(entry.get("refuse_args"), str):
                keys.add(entry["refuse_args"])
    for path in (p for root in roots for p in sorted((root / "skills").glob("*.yaml"))):  # i `say` delle azioni delle skill (`action:`)
        try:
            data = _parsed(str(path), path.stat().st_mtime_ns)
        except (OSError, yaml.YAMLError):
            continue
        action = data.get("action") if isinstance(data, dict) else None
        checks = action.get("checks") if isinstance(action, dict) else None
        keys |= {c["say"] for c in checks or [] if isinstance(c, dict) and isinstance(c.get("say"), str)}
    return keys


def clear_cache() -> None:
    """Svuota le cache di lettura (i test che scrivono file nuovi, la ricarica del codice)."""
    packaged_entries.cache_clear()
    _parsed.cache_clear()
