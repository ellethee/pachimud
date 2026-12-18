"""Il rapporto della validazione: `Issue`, `Report`, `Index`, i livelli `ERROR`/`WARNING` e `yaml_line`.

Modulo foglia (non importa `validate` ne' i controlli): `validate.py`, i `*check.py` e i controlli delle estensioni lo importano in cima,
senza import locali per rompere cicli."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

from pachimud.config.schema.pachimud import TriggersConfig

from . import keycheck

ERROR, WARNING = "error", "warning"


@dataclass(frozen=True)
class Issue:
    """Un problema trovato nei contenuti."""

    level: str
    code: str
    message: str
    file: str | None = None
    line: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Il problema come dizionario (per `--json`)."""
        return {"level": self.level, "severity": self.level, "code": self.code, "message": self.message, "file": self.file, "line": self.line}

    def format(self) -> str:
        """Una riga di testo: `ERRORE codice file:riga messaggio`."""
        where = self.file or "-"
        if self.file and self.line:
            where = f"{self.file}:{self.line}"
        return f"{'ERRORE ' if self.level == ERROR else 'AVVISO '} {self.code:<22} {where}  {self.message}"


@dataclass
class Index:
    """Gli id e i vnum definiti dai contenuti (per i riferimenti incrociati e per `pachimud new`)."""

    races: set[str] = field(default_factory=set)
    classes: set[str] = field(default_factory=set)
    skills: set[str] = field(default_factory=set)
    abbreviations: set[str] = field(default_factory=set)
    """Le sigle delle classi (in minuscolo): servono a non crearne una uguale."""
    class_indexes: set[int] = field(default_factory=set)
    """Gli `index` delle classi (il bit multiclasse): `pachimud new class` prende il primo libero."""
    zones: dict[int, str] = field(default_factory=dict)
    """Vnum di zona -> `zone_id`."""
    zone_ranges: list[tuple[int, int, str]] = field(default_factory=list)
    """Intervalli di vnum (`bottom`, `top`, `zone_id`) delle zone con stanze."""
    rooms: dict[int, str] = field(default_factory=dict)
    mobs: dict[int, str] = field(default_factory=dict)
    objects: dict[int, str] = field(default_factory=dict)
    """Vnum -> file che lo definisce (l'ultimo, come il gioco)."""
    quests: dict[str, str] = field(default_factory=dict)
    """Id delle quest di zona -> file che le definisce."""
    commands: set[str] = field(default_factory=set)
    """I nomi dei comandi (registrati, dichiarati in YAML, social): `pachimud new command` non ne crea uno omonimo."""
    actions: set[str] = field(default_factory=set)
    """Le skill con `action:`: un comando `type: skill` deve nominarne una."""


@dataclass
class Report:
    """L'esito della validazione: i problemi e l'indice dei contenuti."""

    issues: list[Issue] = field(default_factory=list)
    index: Index = field(default_factory=Index)
    summary: dict[str, dict[str, Any]] = field(default_factory=dict)
    """Il riepilogo per zona (`summary.build_summary`), per `validate --report`."""
    known_keys: frozenset[str] = frozenset()
    """Chiavi YAML in piu' ammesse (`validate.known_keys`): non danno `unknown-key`."""
    triggers: TriggersConfig = field(default_factory=TriggersConfig)
    """La sezione `triggers:` della configurazione: i tetti di `mpgiveexp`/`mpgivemoney` (`trigger-give-capped`)."""

    def add(self, level: str, code: str, message: str, file: Path | str | None = None, line: int | None = None) -> None:
        """Aggiunge un problema."""
        self.issues.append(Issue(level, code, message, str(file) if file else None, line))

    @property
    def errors(self) -> list[Issue]:
        """Gli errori."""
        return [i for i in self.issues if i.level == ERROR]

    @property
    def warnings(self) -> list[Issue]:
        """Gli avvisi."""
        return [i for i in self.issues if i.level == WARNING]

    def ok(self, strict: bool = False) -> bool:
        """Nessun errore (e, con `strict`, nessun avviso)."""
        return not self.errors and not (strict and self.warnings)

    def unknown_keys(self, path: Path, models: list[type[BaseModel]], data: Any) -> None:
        """Avvisa delle chiavi di `data` (letto da `path`) che i `models` non conoscono, con un suggerimento."""
        for loc, key, close in keycheck.unknown_keys(models, data, self.known_keys):
            hint = f": forse volevi '{close}'?" if close else ""
            self.add(WARNING, "unknown-key", f"chiave sconosciuta '{key}' (viene ignorata){hint}", path, yaml_line(path, loc))

    def to_dict(self) -> dict[str, Any]:
        """Il rapporto come dizionario (per `--json`)."""
        return {
            "ok": self.ok(),
            "errors": len(self.errors),
            "warnings": len(self.warnings),
            "issues": [i.to_dict() for i in sorted(self.issues, key=_order)],
        }


def _order(issue: Issue) -> tuple[int, str, int, str]:
    """Ordine di stampa: errori prima, poi per file e riga."""
    return (0 if issue.level == ERROR else 1, issue.file or "", issue.line or 0, issue.code)


def _composed(path: Path) -> yaml.Node | None:
    """L'albero YAML di `path` (nodi con le righe), riletto solo se il file cambia: `yaml_line` si chiama a ogni problema."""
    try:
        return _compose_cached(str(path), path.stat().st_mtime_ns)
    except (OSError, yaml.YAMLError):
        return None


@lru_cache(maxsize=64)
def _compose_cached(path: str, _mtime_ns: int) -> yaml.Node | None:
    """`yaml.compose` di un file, in cache per (percorso, data di modifica)."""
    return yaml.compose(Path(path).read_text(encoding="utf-8"))


def yaml_line(path: Path, loc: tuple[Any, ...]) -> int | None:
    """La riga (da 1) in `path` della voce indicata da `loc` (chiavi e indici, come `loc` di Pydantic); quella piu' vicina se
    il percorso non si trova per intero, `None` se il file non si legge."""
    node = _composed(path)
    if node is None:
        return None
    line = node.start_mark.line + 1
    for part in loc:
        if isinstance(node, yaml.MappingNode):
            found = next(((k, v) for k, v in node.value if k.value == str(part)), None)
            if found is None:
                break
            node, line = found[1], found[0].start_mark.line + 1
        elif isinstance(node, yaml.SequenceNode) and isinstance(part, int) and part < len(node.value):
            node = node.value[part]
            line = node.start_mark.line + 1
        else:
            break
    return line


def _schema_issues(report: Report, path: Path, exc: ValidationError, offset: tuple[Any, ...] = ()) -> None:
    """Un problema `schema` per ogni errore di Pydantic."""
    for err in exc.errors():
        loc = tuple(err["loc"])
        report.add(ERROR, "schema", f"{'.'.join(str(p) for p in loc)}: {err['msg']}", path, yaml_line(path, offset + loc))


def _exception_issue(report: Report, path: Path, exc: Exception) -> None:
    """Un problema per un'eccezione di lettura di un file."""
    if isinstance(exc, yaml.YAMLError):
        mark = getattr(exc, "problem_mark", None)
        report.add(ERROR, "yaml-syntax", str(getattr(exc, "problem", None) or exc).splitlines()[0], path, mark.line + 1 if mark else None)
    elif isinstance(exc, KeyError):
        report.add(ERROR, "id-missing", f"manca il campo {exc}", path)
    elif "extends" in str(exc):
        report.add(ERROR, "extends-unknown", str(exc).removeprefix(f"{path}: "), path)
    else:
        report.add(ERROR, "load-error", f"{type(exc).__name__}: {exc}", path)
