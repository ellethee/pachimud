"""Ricarica a caldo dei contenuti (razze, classi, skill, tabelle, social, comandi, cataloghi) dagli strati su disco.

Tutto o niente: si legge in oggetti nuovi e solo se va tutto bene si sostituiscono i registri del server. Non tocca
giocatori connessi, mondo (zone, stanze, mob) e database."""

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pachimud.character.ability_tables import load_ability_tables
from pachimud.character.classes.manager import ClassManager
from pachimud.character.liquids import load_liquids
from pachimud.character.progression import load_progression
from pachimud.character.race.manager import RaceManager
from pachimud.command import definitions as command_definitions
from pachimud.command.layers import DECLARED, apply_command_definitions
from pachimud.config import tables
from pachimud.command.registry import COMMANDS, GROUPS
from pachimud.extensions import reload_extensions
from pachimud.skill.manager import SkillManager
from pachimud.social import load_socials, register_socials
from pachimud.social.actions import GROUP as SOCIAL_GROUP

from .validate import ERROR, validate_content

if TYPE_CHECKING:
    from pachimud.server.pachimud_server import PachimudServer

KINDS = ("races", "classes", "skills", "tables", "socials", "commands", "locales", "extensions")
"""Le categorie ricaricabili; `all` le ricarica tutte tranne `extensions` (il codice Python si ricarica solo se chiesto)."""
FOLDERS = {"extensions": "extensions", "races": "races", "classes": "classes", "skills": "skills", "tables": "tables", "socials": "tables", "commands": "commands", "locales": "locales"}


class ReloadError(Exception):
    """La ricarica non e' riuscita e nulla e' cambiato; `issues` sono i problemi (file e riga) come in `validate --json`."""

    def __init__(self, message: str, issues: list[dict[str, Any]]) -> None:
        super().__init__(message)
        self.issues = issues


def _failed(exc: Exception, file: str | None = None) -> dict[str, Any]:
    """Il problema `load-failed` per un'eccezione (stessa forma di `validate --json`)."""
    return {"level": ERROR, "severity": ERROR, "code": "load-failed", "message": f"{type(exc).__name__}: {exc}", "file": file, "line": None}


def _errors(srv: "PachimudServer", exc: Exception, wanted: Callable[[str], bool]) -> list[dict[str, Any]]:
    """Gli errori di `validate_content` nei file per cui `wanted(file)` e' vero; se non ce n'e', l'eccezione stessa."""
    cfg = srv.cfg
    try:
        report = validate_content(cfg.definition_roots, cfg.default_language, list(cfg.extensions), cfg.start_room)
    except Exception:  # noqa: BLE001 - la validazione non deve nascondere l'errore vero
        report = None
    found = [i.to_dict() for i in report.errors if i.file and wanted(i.file)] if report else []
    return found or [_failed(exc)]


def _issues(srv: "PachimudServer", kinds: list[str], exc: Exception) -> list[dict[str, Any]]:
    """Gli errori di `validate_content` nelle cartelle delle categorie chieste; se non ce n'e', l'eccezione stessa."""
    folders = {f"/{FOLDERS[k]}/" for k in kinds}
    return _errors(srv, exc, lambda file: any(f in file.replace("\\", "/") for f in folders))


def zone_issues(srv: "PachimudServer", zone: Any, exc: Exception) -> list[dict[str, Any]]:
    """Gli errori di `validate_content` nei file della zona (stessa forma di `content.reload`); se non ce n'e', l'eccezione stessa."""
    roots = [p.resolve() for p in zone.paths]
    return _errors(srv, exc, lambda file: any(r in Path(file).resolve().parents for r in roots))


def reload_content(srv: "PachimudServer", kind: str) -> dict[str, list[str]]:
    """Ricarica `kind` (una di `KINDS` o `all`). Ritorna per ogni categoria gli id ricaricati; con un errore alza `ReloadError`
    e il server resta com'era.

    shortcut: i personaggi gia' in gioco tengono i vecchi oggetti razza/classe finche' non rientrano; gli hook Python
    (`@spell_handler`, estensioni) si ricaricano solo con `extensions` (`extensions.reload_extensions`); il codice di PachiMud no."""
    if kind == "extensions":
        return _reload_extensions(srv)
    kinds: list[str] = [k for k in KINDS if k != "extensions"] if kind == "all" else [kind]
    out = _install(srv, _read(srv, kinds))
    if "commands" in kinds:  # dopo i social: i loro comandi devono esserci perche' gli alias di lingua si agganciano
        out["commands"] = _apply_commands(srv)
    return out


def _reload_extensions(srv: "PachimudServer") -> dict[str, list[str]]:
    """Il codice delle estensioni, tutto o niente; i contenuti YAML si ricaricano con le altre categorie."""
    try:
        loaded = reload_extensions(list(srv.cfg.extensions))
        apply_command_definitions(srv.cfg.definition_roots)  # le voci di definitions/commands delle estensioni (e i loro comandi dichiarati)
        tables.apply_tables(srv.cfg.definition_roots)  # i cataloghi di tables/ delle estensioni
        return {"extensions": loaded}
    except Exception as exc:
        raise ReloadError(str(exc), [_failed(exc)]) from exc


def _read_managers(srv: "PachimudServer", kinds: list[str], new: dict[str, Any]) -> None:
    """Razze, classi e skill lette in manager nuovi (il server non cambia); razze e classi non possono restare vuote."""
    if "races" in kinds:
        m = RaceManager(srv)
        m.load_races()
        if not m.races:
            raise ValueError("nessuna razza")
        new["races"] = m.races
    if "classes" in kinds:
        c = ClassManager(srv)
        c.load_classes()
        if not c.classes:
            raise ValueError("nessuna classe")
        new["classes"] = c.classes
    if "skills" in kinds:
        s = SkillManager(srv)
        s.load_skills()
        new["skills"] = s.skills


def _read(srv: "PachimudServer", kinds: list[str]) -> dict[str, Any]:
    """Legge le categorie `kinds` in oggetti nuovi; con un errore alza `ReloadError`."""
    new: dict[str, Any] = {}
    try:
        _read_managers(srv, kinds, new)
        if "tables" in kinds:
            new["tables"] = (load_ability_tables(srv.cfg.definition_roots), load_liquids(srv.cfg.definition_roots), load_progression(srv.cfg.definition_roots))
        if "socials" in kinds:
            new["socials"] = load_socials(srv.cfg.definition_roots)
        if "commands" in kinds:
            command_definitions.clear_cache()  # i file YAML si rileggono
            _check_commands(srv)
        if "locales" in kinds:
            new["locales"] = srv._load_locales()
        if "tables" in kinds:  # per ultimi: si installano subito (tutto o niente), dopo che il resto si e' letto senza errori
            tables.apply_tables(srv.cfg.definition_roots)
            new["catalogs"] = sorted(tables.MODELS)
    except ReloadError:
        raise
    except Exception as exc:
        raise ReloadError(str(exc), _issues(srv, kinds, exc)) from exc
    return new


def _install(srv: "PachimudServer", new: dict[str, Any]) -> dict[str, list[str]]:
    """Sostituisce i registri del server con cio' che `_read` ha letto; ritorna per ogni categoria gli id."""
    out: dict[str, list[str]] = {}
    if "races" in new:
        srv.race_manager.races.clear()
        srv.race_manager.races.update(new["races"])
        out["races"] = sorted(new["races"])
    if "classes" in new:
        srv.class_manager.classes.clear()
        srv.class_manager.classes.update(new["classes"])
        out["classes"] = sorted(new["classes"])
    if "skills" in new:
        srv.skill_manager.skills.clear()
        srv.skill_manager.skills.update(new["skills"])
        out["skills"] = sorted(new["skills"])
    if "tables" in new:
        srv.ability_tables, srv.liquids, srv.progression = new["tables"]
        out["tables"] = ["ability_scores", "progression", *new["catalogs"], *sorted(srv.liquids)]
    if "socials" in new:
        _swap_socials(srv, new["socials"])
        out["socials"] = sorted(srv.socials)
    if "locales" in new:
        srv.i18n = new["locales"]
        out["locales"] = sorted(srv.i18n.catalogs)
    return out


def _check_commands(srv: "PachimudServer") -> None:
    """Prima di toccare il registro: un file di `definitions/commands` che non si legge (YAML) o con una voce fuori schema (`min_level: [1]`,
    chiave sbagliata...) blocca la ricarica, come per le altre categorie. Al riavvio e in `apply_command_definitions` le stesse voci si saltano
    con un avviso. Sola lettura: non usa `validate_content`, che applica gli strati letti dal disco e cambierebbe il registro anche se poi la
    ricarica fallisce."""
    issues: list[dict[str, Any]] = []

    def add(path: Path, exc: Exception) -> None:
        issues.append(_failed(exc, str(path)))

    command_definitions.read_entries(srv.cfg.definition_roots, add)
    if issues:
        raise ReloadError(f"{issues[0]['file']}: {issues[0]['message']}", issues)


def _apply_commands(srv: "PachimudServer") -> list[str]:
    """Applica gli strati di `definitions/commands` (metadati, alias, comandi dichiarati); se qualcosa fallisce il registro torna com'era.
    Ritorna i nomi dei comandi dichiarati in YAML."""
    old = dict(COMMANDS)
    try:
        apply_command_definitions(srv.cfg.definition_roots)
    except Exception as exc:
        COMMANDS.clear()
        COMMANDS.update(old)
        raise ReloadError(str(exc), [_failed(exc)]) from exc
    return sorted(DECLARED)


def _swap_socials(srv: "PachimudServer", socials: dict[str, Any]) -> None:
    """Toglie i comandi dei vecchi social e registra i nuovi (un comando vero con lo stesso nome vince, come all'avvio)."""
    _, old_cmds = GROUPS.get(SOCIAL_GROUP, ("", []))
    for name in [n for n, fn in COMMANDS.items() if fn in old_cmds]:
        del COMMANDS[name]
    GROUPS.pop(SOCIAL_GROUP, None)
    srv.socials = socials
    register_socials(socials)
