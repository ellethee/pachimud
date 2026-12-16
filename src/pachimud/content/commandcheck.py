"""Controlli di `pachimud validate` su `definitions/commands/*.yaml` (alias, metadati e comandi dichiarati; `docs/contenuti.md`).

Errori: `command-file-invalid` (il file non ha la forma `commands: {nome: {...}}`), `schema` (valore non valido: `min_position`
sconosciuta, `min_level` fuori scala, campi mancanti di un `type`), `command-unknown` (la voce nomina un comando che non esiste e non
dichiara un `type`), `command-declared-exists` (dichiara un comando che esiste gia' in Python), `command-group-missing` (un comando
dichiarato senza `group`), `command-alias-duplicate` (lo stesso alias su due comandi), `command-alias-shadows` (un alias proprio e' il
nome di un altro comando), `command-alias-invalid` (con spazi), `command-message-missing` (chiave di `messages` assente in una lingua),
`command-skill-missing` (un `type: skill` nomina una skill che non c'e' o non ha `action:`).
Avvisi: `command-alias-skipped` (un alias di lingua o un nome breve non si registra: nome gia' preso o abbreviazione di un comando
inglese), `command-alias-case` (maiuscole: non si raggiungerebbe mai), `command-help-missing` (a un comando dichiarato mancano
`help.usage`/`help.description` nel catalogo), `command-text-missing` (un `text` senza file in nessuna cartella)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml
from pydantic import ValidationError

from pachimud.config.loader import YamlLoader
from .report import ERROR, Report, WARNING, _exception_issue, _schema_issues, yaml_line

if TYPE_CHECKING:
    from pachimud.command.definitions import CommandEntry



def _read(report: "Report", path: Path) -> dict[str, CommandEntry] | None:
    """Le voci del file validate con lo schema una per una (una voce errata non nasconde le altre); ogni problema diventa una voce del
    rapporto con la sua riga. `None` se il file non si legge o non ha la forma `commands: {...}`."""
    from pachimud.command.definitions import CommandEntry, CommandsFile, fix_entry  # in funzione: rompe un ciclo di import


    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=YamlLoader)
    except (OSError, yaml.YAMLError) as exc:
        _exception_issue(report, path, exc)
        return None
    if not isinstance(data, dict) or not isinstance(data.get("commands") or {}, dict):
        report.add(ERROR, "command-file-invalid", "atteso `commands:` con una voce per comando", path)
        return None
    report.unknown_keys(path, [CommandsFile], data)
    entries: dict[str, CommandEntry] = {}
    for name, raw in (data.get("commands") or {}).items():
        try:
            entries[str(name)] = CommandEntry.model_validate(fix_entry(raw) if isinstance(raw, dict) else raw)
        except ValidationError as exc:
            _schema_issues(report, path, exc, ("commands", name))
    return entries


def _names(entry: CommandEntry) -> list[tuple[str, str]]:
    """Gli alias di una voce con il campo che li porta: `aliases`, `lang_aliases` o `shortcuts`."""
    return [*((a, "aliases") for a in entry.aliases or []), *((a, "shortcuts") for a in entry.shortcuts or []),
            *((a, "lang_aliases") for names in (entry.lang_aliases or {}).values() for a in names)]


def check_commands(report: "Report", roots: list[Path], catalogs: dict[str, dict[str, str]], socials: set[str]) -> None:
    """Controlla ogni file di `commands/` degli strati `roots` (le estensioni sono gia' caricate); `catalogs`: lingua -> chiavi -> testo."""
    from pachimud.command import layers  # in funzione: rompe un ciclo di import
    from pachimud.command.definitions import SUBDIR, read_entries
    from pachimud.command.registry import COMMANDS


    files = [(p, f) for root in roots for p in sorted((root / SUBDIR).glob("*.yaml")) if (f := _read(report, p)) is not None]
    declared = {n.lower() for _, f in files for n, e in f.items() if e.type}
    with layers.trial(roots) as skipped:
        real = {c.name for c in COMMANDS.values()} - set(layers.DECLARED)
        known = {c.name for c in COMMANDS.values()} | declared | socials
        report.index.commands |= known
        owners: dict[str, tuple[str, Path, int | None]] = {}
        for path, file in files:
            for name, entry in file.items():
                _check_entry(report, roots, path, name, entry, known, real, owners, catalogs)
        _check_declared(report, files, catalogs)
        entries = read_entries(roots, on_error=lambda *_: None)
        for alias, target, reason in skipped:
            where = next(((p, yaml_line(p, ("commands", n))) for p, n, e in entries if n.lower() == target and alias in str(e)), (None, None))
            report.add(WARNING, "command-alias-skipped", f"l'alias '{alias}' di '{target}' non si registra: {reason}", *where)


def _check_entry(report: "Report", roots: list[Path], path: Path, name: str, entry: CommandEntry, known: set[str], real: set[str],
                 owners: dict[str, tuple[str, Path, int | None]], catalogs: dict[str, dict[str, str]]) -> None:
    """Una voce di `commands/*.yaml`: il comando esiste (o si dichiara), i suoi alias, i messaggi, il testo, la skill."""
    key = name.lower()

    def at(*loc: Any) -> int | None:
        """Riga nel YAML della voce di comando `name` per la segnalazione."""
        return yaml_line(path, ("commands", name, *loc))

    if key not in known:
        report.add(ERROR, "command-unknown", f"il comando '{name}' non esiste (e la voce non ha `type`)", path, at())
    if entry.type and key in real:
        report.add(ERROR, "command-declared-exists", f"il comando '{name}' esiste gia' in Python: non si puo' dichiarare con `type`", path, at("type"))
    _check_aliases(report, path, name, entry, known, owners, at)
    if entry.type == "position" or entry.type == "toggle":
        _check_messages(report, path, name, entry, catalogs, at)
    if entry.type == "text":
        _check_text(report, roots, path, name, entry, at)
    if entry.type == "skill" and entry.skill not in report.index.actions:
        report.add(ERROR, "command-skill-missing", f"{name}: la skill '{entry.skill}' non c'e' o non ha `action:`", path, at("skill"))
    if entry.type == "toggle" and entry.scope == "server" and entry.flag and not entry.flag.isidentifier():
        report.add(ERROR, "schema", f"flag: '{entry.flag}' non e' un nome di attributo valido", path, at("flag"))


def _check_aliases(report: "Report", path: Path, name: str, entry: CommandEntry, known: set[str], owners: dict[str, tuple[str, Path, int | None]], at: Any) -> None:
    """Alias, scorciatoie e alias di lingua di una voce: non vuoti, minuscoli, non gia' di un altro comando, non il nome di un altro comando."""
    key = name.lower()
    for alias, field in _names(entry):
        if not alias or any(c.isspace() for c in alias):
            report.add(ERROR, "command-alias-invalid", f"l'alias '{alias}' di '{name}' e' vuoto o ha spazi", path, at(field))
        elif alias != alias.lower():
            report.add(WARNING, "command-alias-case", f"l'alias '{alias}' di '{name}' ha maiuscole: si digita in minuscolo e non si raggiungerebbe", path, at(field))
        if (other := owners.get(alias.lower())) and other[0] != key:
            report.add(ERROR, "command-alias-duplicate", f"l'alias '{alias}' e' gia' di '{other[0]}' ({other[1]}:{other[2]})", path, at(field))
        owners.setdefault(alias.lower(), (key, path, at(field)))
        if field == "aliases" and alias.lower() in known - {key}:
            report.add(ERROR, "command-alias-shadows", f"l'alias '{alias}' di '{name}' e' il nome di un altro comando", path, at("aliases"))


def _check_messages(report: "Report", path: Path, name: str, entry: CommandEntry, catalogs: dict[str, dict[str, str]], at: Any) -> None:
    """Le chiavi di `messages` (e `refuse_args`) esistono nel catalogo di ogni lingua."""

    keys = [(f"messages.{k}", v) for k, v in (entry.messages or {}).items()] + ([("refuse_args", entry.refuse_args)] if entry.refuse_args else [])
    for field, key in keys:
        for lang, catalog in catalogs.items():
            if key not in catalog:
                report.add(ERROR, "command-message-missing", f"{name}: [{lang}] la chiave {key} ({field}) non e' nei cataloghi", path, at(*field.split(".")))


def _check_text(report: "Report", roots: list[Path], path: Path, name: str, entry: CommandEntry, at: Any) -> None:
    """Il testo di un `text` esiste in almeno una cartella di contenuti."""

    text = entry.text or name
    if not any(True for root in roots for _ in (root / "texts").glob(f"{text}*.txt")):
        report.add(WARNING, "command-text-missing", f"{name}: nessun file texts/{text}.<lingua>.txt in nessuna cartella di contenuti", path, at("text") or at())


def _check_declared(report: "Report", files: list[tuple[Path, dict[str, CommandEntry]]], catalogs: dict[str, dict[str, str]]) -> None:
    """I comandi dichiarati (fondendo le voci di piu' strati) hanno un gruppo e le voci di aiuto nel catalogo."""
    from pachimud.command.definitions import fold_kind  # in funzione: rompe un ciclo di import


    merged: dict[str, list[dict[str, Any]]] = {}
    first: dict[str, tuple[Path, str]] = {}
    for path, file in files:
        for name, entry in file.items():
            merged.setdefault(name.lower(), []).append(entry.model_dump(exclude_none=True))
            first.setdefault(name.lower(), (path, name))
    for key, entries in merged.items():
        spec = fold_kind(entries)
        if spec is None:
            continue
        path, name = first[key]
        line = yaml_line(path, ("commands", name))
        if not spec.get("group"):
            report.add(ERROR, "command-group-missing", f"{name}: un comando dichiarato vuole `group`", path, line)
            continue
        for lang, catalog in catalogs.items():
            for part in ("usage", "description"):
                if (k := f"commands.{spec['group']}.{key}.help.{part}") not in catalog:
                    report.add(WARNING, "command-help-missing", f"{name}: [{lang}] manca la chiave {k}", path, line)
