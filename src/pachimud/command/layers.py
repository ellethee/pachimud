"""Applica gli strati di `definitions/commands/*.yaml` ai comandi registrati: metadati, alias, comandi dichiarati.

`apply_command_definitions(roots)` va chiamata quando le cartelle di contenuti sono note (all'avvio, dopo aver caricato le estensioni):
`discover_commands()` applica solo lo strato di serie, gli altri non sono ancora conosciuti. Si puo' richiamare quante volte si vuole.

Gli alias hanno tre regole (la precedenza e' sempre dell'inglese):

- `aliases` (e quelli del decoratore): nomi propri del comando, sempre registrati;
- `lang_aliases` (i verbi italiani): sempre attivi in qualunque lingua del giocatore, ma un nome gia' preso da un altro
  comando, o che sarebbe l'abbreviazione di un comando esistente (`do` per `down`), non si registra e finisce in `SKIPPED`;
- `shortcuts` (`o`, `f`, `for`...): valgono anche se sono l'abbreviazione di un comando; un nome gia' preso da un comando resta suo.

Gli alias di lingua e i nomi brevi si mettono in coda al registro, nell'ordine delle voci (le abbreviazioni scelgono il primo che combacia)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from logging import getLogger
from pathlib import Path
from typing import Any

from .definitions import KIND_FIELDS, PACKAGED, Entry, Meta, by_name, fold_kind, fold_langs, fold_meta, fold_names, read_entries
from . import declared
from .registry import COMMANDS, GROUPS, CommandWithInfos, set_meta, unregister_command

log = getLogger(__name__)

SKIPPED: list[tuple[str, str, str]] = []
"""Alias non registrati nell'ultima applicazione: (alias, comando, motivo)."""
DECLARED: dict[str, tuple[CommandWithInfos, dict[str, Any]]] = {}
"""I comandi dichiarati in YAML che sono registrati: nome -> (comando, campi con cui e' stato costruito)."""

_applied: set[str] = set()
"""Gli alias di lingua e i nomi brevi gia' messi nel registro (non contano come comandi inglesi nel controllo delle abbreviazioni)."""


@dataclass
class State:
    """Cosa dicono gli strati letti: le voci per comando e gli ordini di applicazione degli alias."""

    roots: list[Path] = field(default_factory=lambda: [PACKAGED])
    entries: list[Entry] = field(default_factory=list)
    by_name: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    weak: list[tuple[str, list[str]]] = field(default_factory=list)
    """(comando, alias di lingua) nell'ordine in cui compaiono le voci con `lang_aliases`."""
    short: list[tuple[str, list[str]]] = field(default_factory=list)
    """(comando, nomi brevi) nell'ordine delle voci con `shortcuts`."""


_state = State()


def current_roots() -> list[Path]:
    """Le cartelle dell'ultima applicazione (da risuonare dopo una ricarica del codice)."""
    return list(_state.roots)


def _read(roots: list[Path]) -> State:
    """Legge gli strati e prepara gli ordini degli alias; un file che non si legge o una voce fuori schema si loggano e si saltano (`validate` ne da' file e riga)."""
    entries = read_entries(roots, on_error=lambda path, exc: log.warning("Comandi: %s saltato: %s", path, exc))
    grouped = by_name(entries)
    weak_order: dict[str, None] = {}
    short_order: dict[str, None] = {}
    for _path, name, entry in entries:
        if entry.get("lang_aliases"):
            weak_order[name.lower()] = None
        if any(k.lstrip("+-") == "shortcuts" for k in entry):
            short_order[name.lower()] = None
    weak = [(n, [a for names in fold_langs(grouped[n]).values() for a in names]) for n in weak_order]
    short = [(n, fold_names(grouped[n], "shortcuts")) for n in short_order]
    return State(roots, entries, grouped, weak, short)


def apply_command_definitions(roots: list[Path] | None = None) -> int:
    """Rilegge gli strati di `roots` (default: solo quello di serie) e li applica: dichiara i comandi con `type`, mette i metadati sui
    comandi registrati, riconcilia gli alias. Ritorna quanti alias di lingua e nomi brevi ha aggiunto."""
    global _state
    _state = _read(list(roots) if roots is not None else [PACKAGED])
    _declare(_state)
    for cmd in dict.fromkeys(COMMANDS.values()):
        _reconcile(cmd, fold_meta(cmd.defaults, _state.by_name.get(cmd.name, ())))
    return apply_aliases()


@contextmanager
def trial(roots: list[Path]) -> Iterator[list[tuple[str, str, str]]]:
    """Applica `roots` per vedere cosa succederebbe (per `validate`): da' gli alias scartati; a fine blocco il registro torna agli strati di prima."""
    before = current_roots()
    apply_command_definitions(roots)
    try:
        yield list(SKIPPED)
    finally:
        apply_command_definitions(before)


def _declare(state: State) -> None:
    """Registra i comandi con `type` che mancano (o sono cambiati) e toglie quelli che gli strati non dichiarano piu'. Si registrano
    nell'ordine delle voci con `type` (conta per le abbreviazioni)."""
    order = dict.fromkeys(name.lower() for _path, name, entry in state.entries if entry.get("type"))
    wanted = {n: spec for n in order if (spec := fold_kind(state.by_name[n])) is not None}
    for name in [n for n in DECLARED if n not in wanted]:
        _drop(name)
    for name, spec in wanted.items():
        current = DECLARED.get(name)
        kind = {k: spec[k] for k in KIND_FIELDS if k in spec}  # alias, livello... cambiano il comando che c'e', non lo rifanno
        if current is not None and COMMANDS.get(name) is current[0] and current[1] == kind:
            continue
        if name in COMMANDS and (current is None or COMMANDS[name] is not current[0]):
            log.warning("Comando '%s': dichiarato in YAML ma esiste gia' in Python, resta quello", name)
            continue
        _drop(name)
        DECLARED[name] = (cmd := declared.declare(name, spec), kind)
        if spec.get("before"):
            _place_before(cmd, str(spec["before"]).lower())


def _place_before(cmd: CommandWithInfos, anchor: str) -> None:
    """Mette il nome di `cmd` e i suoi alias nel registro (e `cmd` nel suo gruppo) subito prima di `anchor`: le abbreviazioni scelgono il
    primo che combacia. Se `anchor` non c'e' resta dov'e' (in coda)."""
    if anchor not in COMMANDS:
        log.warning("Comando '%s': before '%s' non esiste, resta in coda", cmd.name, anchor)
        return
    items = [(k, v) for k, v in COMMANDS.items() if v is not cmd]
    at = next(i for i, (k, _) in enumerate(items) if k == anchor)
    items[at:at] = [(k, v) for k, v in COMMANDS.items() if v is cmd]
    COMMANDS.clear()
    COMMANDS.update(items)
    members = GROUPS[cmd.group][1]
    members.remove(cmd)
    members.insert(members.index(COMMANDS[anchor]) if COMMANDS[anchor] in members else len(members), cmd)


def _drop(name: str) -> None:
    """Toglie dal registro e dai gruppi il comando dichiarato `name` (se c'e')."""
    if (found := DECLARED.pop(name, None)) is None:
        return
    cmd = found[0]
    if COMMANDS.get(name) is cmd:
        unregister_command(name)
    for group in [g for g, (_, funcs) in GROUPS.items() if cmd in funcs]:
        GROUPS[group][1].remove(cmd)
        if not GROUPS[group][1]:
            del GROUPS[group]


def _reconcile(cmd: CommandWithInfos, meta: Meta) -> None:
    """Porta `cmd` ai valori di `meta`: attributi, gruppo e alias propri nel registro (quelli di lingua restano)."""
    old_group = cmd.group
    set_meta(cmd, meta)
    if meta.group != old_group:  # solo la tabella di `help` e `comandi`: la chiave del catalogo resta quella di quando e' nato
        if cmd in GROUPS.get(old_group, ("", []))[1]:
            GROUPS[old_group][1].remove(cmd)
            if not GROUPS[old_group][1]:
                del GROUPS[old_group]
        description, members = GROUPS.setdefault(meta.group, (meta.group_description, []))
        GROUPS[meta.group] = (description or meta.group_description, members)  # il gruppo gia' esistente senza descrizione la prende
        members.append(cmd)
    weak = tuple(a for a in cmd.aliases if a in _applied)
    if meta.aliases != cmd.hard_aliases:
        for alias in set(cmd.hard_aliases) - set(meta.aliases):
            if COMMANDS.get(alias.lower()) is cmd:
                del COMMANDS[alias.lower()]
        kept = []
        for alias in meta.aliases:
            if COMMANDS.setdefault(alias.lower(), cmd) is cmd:
                kept.append(alias)
            else:
                log.warning("Alias '%s' di '%s' gia' del comando '%s': non registrato", alias, cmd.name, COMMANDS[alias.lower()].name)
        cmd.hard_aliases = tuple(kept)
        _place_aliases(cmd)
    cmd.aliases = (*cmd.hard_aliases, *weak)


def _place_aliases(cmd: CommandWithInfos) -> None:
    """Mette gli alias propri di `cmd` subito dopo il suo nome, come quelli del decoratore: le abbreviazioni scelgono il primo che combacia,
    e un alias dato da un YAML di estensione altrimenti finirebbe in coda."""
    own = {a.lower() for a in cmd.hard_aliases}
    items = [(k, v) for k, v in COMMANDS.items() if v is not cmd or k not in own]
    at = next((i for i, (k, v) in enumerate(items) if k == cmd.name and v is cmd), None)
    if at is None:
        return
    items[at + 1:at + 1] = [(a.lower(), cmd) for a in cmd.hard_aliases]
    COMMANDS.clear()
    COMMANDS.update(items)


def _forget_stale_aliases() -> None:
    """Un alias che gli strati non danno piu' (estensione tolta, voce cambiata) esce dal registro."""
    wanted = {a for _, names in (*_state.weak, *_state.short) for a in names}
    for alias in _applied - wanted:
        if (cmd := COMMANDS.get(alias)) is not None:
            del COMMANDS[alias]
            cmd.aliases = tuple(a for a in cmd.aliases if a != alias)
        _applied.discard(alias)


def _apply_weak() -> int:
    """Gli alias di lingua: non prendono il posto di un comando e non sono l'abbreviazione di uno inglese. Ritorna quanti ne aggiunge."""
    added = 0
    for target, names in _state.weak:
        cmd = COMMANDS.get(target)
        if cmd is None or cmd.name != target:
            continue
        for alias in names:
            if alias == target or COMMANDS.get(alias) is cmd:
                continue
            if alias in COMMANDS:
                SKIPPED.append((alias, target, f"gia' il comando {COMMANDS[alias].name}"))
            elif any(k.startswith(alias) for k in COMMANDS if k not in _applied):
                SKIPPED.append((alias, target, "abbreviazione di un comando inglese"))
            else:
                COMMANDS[alias] = cmd
                if alias not in cmd.aliases:
                    cmd.aliases = (*cmd.aliases, alias)
                _applied.add(alias)
                added += 1
    return added


def _apply_short() -> int:
    """I nomi brevi: si registrano se il nome e' libero. Ritorna quanti ne aggiunge."""
    added = 0
    for target, names in _state.short:
        cmd = COMMANDS.get(target)
        if cmd is None or cmd.name != target:
            continue
        for alias in names:
            if alias in COMMANDS and COMMANDS[alias] is not cmd and alias not in _applied:
                SKIPPED.append((alias, target, f"gia' il comando {COMMANDS[alias].name}"))
            elif alias not in COMMANDS:
                COMMANDS[alias] = cmd
                cmd.aliases = (*cmd.aliases, alias)
                _applied.add(alias)
                added += 1
    return added


def apply_aliases() -> int:
    """Aggiunge al registro gli alias di lingua e i nomi brevi dei comandi presenti; ritorna quanti ne ha aggiunti (chiamata ripetibile).

    I comandi non ancora registrati (i social prima di `register_socials`) vengono saltati e ripresi alla chiamata dopo."""
    SKIPPED.clear()
    _forget_stale_aliases()
    added = _apply_weak() + _apply_short()
    for alias in [a for a in COMMANDS if a in _applied]:  # in coda: nelle abbreviazioni l'inglese e i social vengono prima
        COMMANDS[alias] = COMMANDS.pop(alias)
    for alias, target, reason in SKIPPED:
        log.warning("Alias di lingua '%s' di '%s' non registrato: %s", alias, target, reason)
    return added
