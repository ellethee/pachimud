"""`pachimud validate`: carica tutti i contenuti come li carica il server (strati, `extends`, zone) e riporta TUTTI i problemi.

Non avvia il server e non tocca il database: usa gli stessi loader e modelli Pydantic del gioco, ma un file errato non ferma la
lettura. Ogni problema ha un livello (`error` o `warning`), un codice, il file e, quando si ricava, la riga.

Codici degli errori (il gioco non parte, o un contenuto non funziona): `yaml-syntax`, `schema`, `id-missing`, `extends-unknown`,
`load-error`, `table-invalid`, `locale-load`, `locale-missing`, `locale-extra`, `locale-placeholder`, `zone-extends-missing`,
`race-unknown`, `class-unknown`, `skill-unknown`, `exit-target-missing`, `room-missing`, `mob-missing`, `object-missing`,
`shop-object-missing`, `shop-room-missing`, `wear-slot-invalid`, `handler-missing`, `breath-unknown`, `effect-unknown`,
`effect-invalid`, `summon-vnum-missing`, `required-vnum-missing`, `start-room-missing`, `extension-load`, `class-index-duplicate`, `memorize-refusal-unknown`, `spec-unknown`, `quest-duplicate`, `quest-mob-missing`,
`quest-object-missing`, `quest-room-missing`, `quest-requires-missing`, `quest-cycle` (`content/questcheck.py`), `transport-duplicate`, `transport-room-missing`,
`transport-vehicle-flag`, `transport-vehicle-shared` (`content/transportcheck.py`), `invasion-duplicate`, `invasion-room-missing`,
`invasion-room-zone`, `invasion-mob-missing`, `invasion-reward-duplicate`, `invasion-reward-object-missing` (estensione `invasion`), `stable-mount-missing`, `stable-mount-flag`,
`stable-quest-missing` (`content/stablecheck.py`), `wild-duplicate`, `wild-range`, `wild-vnum-collision`, `wild-flag-unknown`,
`wild-link-target-missing` (estensione `wild`), `command-file-invalid`, `command-unknown`, `command-declared-exists`, `command-group-missing`,
`command-alias-duplicate`, `command-alias-shadows`, `command-alias-invalid`, `command-message-missing`, `command-skill-missing` (`content/commandcheck.py`),
`action-invalid`, `action-message-missing` (le azioni delle skill, `action:`),
`flag-alias-duplicate`, `flag-implies-unknown`, `spec-requires-unknown`, `equipment-flag-unknown`, `equipment-slot-missing`, `table-duplicate`
(`content/tablecheck.py`, i cataloghi di `tables/`).

Codici degli avvisi (per `--strict` falliscono): `zone-vnum-collision`, `vnum-duplicate`, `zone-range-overlap`, `room-out-of-range`,
`zone-no-rooms`, `prototypes-only-rooms`, `file-not-loaded`, `translation-missing`, `translation-orphan`, `text-missing-language`, `catalog-missing`, `class-no-race`, `class-abbreviation-duplicate`,
`key-missing`, `door-exit-missing`, `summon-range-missing`, `polymorph-form-missing`, `class-not-defined`, `ability-unknown`, `flag-unknown`, `handler-message-missing`, `flag-inert` (solo con `inert`), `spec-field-missing`, `spec-inert` (solo con `inert`), `item-spell-not-allowed`, `value-range`, `shop-limit`, `shop-hours`, `shop-arbitrage`, `shop-keeper-room`,
`exit-one-way`, `room-unreachable`, `door-state-mismatch`, `door-no-keywords`, `mob-never-loaded`, `object-never-loaded`, `reset-max-low`,
`command-alias-skipped`, `command-alias-case`, `command-help-missing`, `command-text-missing` (`content/commandcheck.py`), `flag-description-missing`, `spec-description-missing` (`content/tablecheck.py`), `wild-link-no-return`, `wild-no-links`, `exit-target-out-of-zone` (solo con `strict`) e il lint di stile `style-room-name`, `style-room-description`, `style-time-word`, `style-short`,
`style-long`, `style-mob-keywords` (soglie e codici da ignorare in `validate:` di `pachimud.yaml`, vedi `options.py`)."""

from __future__ import annotations

import inspect
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

from pachimud.config import tables
from pachimud.config.layers import load_layered
from pachimud.config.loader import YamlLoader
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.config.schema.pachimud import PachimudConfig, TriggersConfig

from . import commandcheck, keycheck, questcheck, stablecheck, style, summary, tablecheck, transportcheck, zonecheck
from .options import ValidateOptions
from pachimud.config.loader import rebase_paths
from pachimud.i18n.cli import _placeholders
from pachimud.i18n.translator import Translator
from pachimud.character.ability_tables import load_ability_tables
from pachimud.character.liquids import load_liquids
from pachimud.character.progression import load_progression
from pachimud.skill.polymorph import load_forms
from pachimud.social.loader import load_socials
from pachimud.character.classes.abilities import ABILITIES, MEMORIZE_REFUSALS, OUTDOOR_SKILLS
from pachimud.character.classes.schema.loader_class import LoaderClass
from pachimud.character.race.schema.loader_race import LoaderRace, class_limit
from pachimud.skill.schema.loader_skill import LoaderSkill
from pachimud.skill.handlers import _OBJECT_HANDLERS, resolve_handler
from pachimud.skill.expr import evaluate, variables
from importlib import import_module
from pachimud.skill import conjuring, object_spells
from pachimud.mob.schema.loader_mob import LoaderMobsFile
from pachimud.object.schema.loader_object import LoaderObjectsFile
from pachimud.zone.room.schema.loader_room import LoaderRoomsFile
from pachimud.quest.schema import LoaderQuestsFile
from pachimud.hooks import ZONE_FILES
from pachimud.transport.schema import LoaderTransportsFile
from pachimud.zone.schema.loader_zone import LoaderResetFile, LoaderZone
from pachimud.fight.breath import known_breaths
from pachimud.command import discover_commands
from pachimud.command.registry import COMMANDS
from pachimud.trigger.engine import CMP
from pachimud.trigger.registry import ACTIONS, CONDITIONS
from pachimud.trigger.schema import MOB_ONLY_MP, MP_VERBS, ROOM_VERBS, VAR_REF, VARIABLES, Condition, IfBlock
from pachimud.character.race.enums import AffectedByFlags
from pachimud.trigger import mpcommands
from pachimud.trigger.schema import ROOM_VERBS
from pachimud.trigger.schema import OWNER_TYPES
from pachimud.content.flags import lookup, normalize, suggest
from pachimud.object.enums import ObjectWearPosition
from pachimud.skill.conjuring import ELEMENTALS, GOLEM_VNUM, ZOMBIE_VNUM
from pachimud.trigger import functions as fn

ERROR, WARNING = "error", "warning"
EFFECT_TYPES = {
    "damage", "heal", "affect", "restore", "summon", "charm", "poison", "remove_affect",
    "object_flag", "object_flags", "object_unflags", "cure_poison", "rejuvenate",
}  # fmt: skip
"""I tipi di effetto che `skill/effects.py` sa eseguire (da aggiornare insieme a `run_effects`)."""
EFFECT_REQUIRED = {
    "damage": ("amount",), "heal": ("amount",), "affect": ("name", "duration"), "restore": ("stat", "amount"), "poison": ("duration",), "rejuvenate": ("years",),
    "remove_affect": ("names",), "object_flag": ("flag",), "object_flags": ("flags",), "object_unflags": ("flags",),
}  # fmt: skip
"""Le chiavi che un effetto deve avere (senza, `run_effects` solleverebbe `KeyError` al lancio)."""
EFFECT_FORMULAS = ("amount", "duration", "max_minus", "years")
"""Le chiavi di un effetto che sono formule (`skill/expr.py`)."""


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


def _load(report: Report, path: Path, model: type[BaseModel]) -> Any | None:
    """Legge `path` e lo valida con `model`; un errore diventa un problema e ritorna `None`."""
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=YamlLoader)
        report.unknown_keys(path, [model], data)
        return model.model_validate(data)
    except ValidationError as exc:
        _schema_issues(report, path, exc)
    except (OSError, yaml.YAMLError) as exc:
        _exception_issue(report, path, exc)
    return None


def _layered(
    report: Report, roots: list[Path], subdir: str, id_key: str, model: type[BaseModel], skip_dotted: bool = False,
    overlay: Callable[[str, dict[str, Any]], None] | None = None,
) -> tuple[dict[str, Any], dict[str, Path]]:
    """Gli elementi a strati di `subdir` (come `load_layered`) validati con `model`: ritorna i modelli e il file di ognuno."""
    origins: dict[str, Path] = {}
    raw = load_layered(
        roots, subdir, id_key, skip_dotted=skip_dotted, on_error=lambda p, e: _exception_issue(report, p, e), origins=origins
    )
    models: dict[str, Any] = {}
    for key, data in raw.items():
        report.unknown_keys(origins[key], [model], data)
        if overlay:
            overlay(key, data)  # le fette delle classi (`races`, `skills`) si applicano prima della validazione
        try:
            models[key] = model.model_validate(data)
        except ValidationError as exc:
            _schema_issues(report, origins[key], exc)
    for root in roots:  # il loader legge solo i file della cartella: quelli in una sottocartella non si caricano
        folder = root / subdir
        for path in sorted(folder.rglob("*.yaml")) if folder.is_dir() else []:
            if path.parent != folder:
                report.add(WARNING, "file-not-loaded", f"{subdir}/ non si legge in profondita': questo file non si carica", path)
    return models, origins


def roots_from_config(cfg_path: str | Path | None) -> tuple[list[Path], dict[str, Any]]:
    """Le cartelle di contenuti di una configurazione e i suoi campi utili (`default_language`, `extensions`, `start_room`, `definition_path`).

    Legge il YAML senza validare il resto (la password del database non serve: `${VARIABILE}` resta com'e'). Senza file (o con
    `cfg_path` `None`) valgono i soli contenuti del pacchetto."""
    raw: dict[str, Any] = {}
    if cfg_path and Path(cfg_path).is_file():

        raw = rebase_paths(yaml.safe_load(Path(cfg_path).read_text(encoding="utf-8")) or {}, Path(cfg_path).resolve().parent)
    cfg = PachimudConfig.model_construct(
        definition_path=raw.get("definition_path", "./definitions") if raw else str(PACKAGED_DEFINITIONS),
        extra_definition_paths=raw.get("extra_definition_paths") or [],
        extensions=raw.get("extensions") or [],
    )
    extras = {
        "default_language": raw.get("default_language", "en"),
        "extensions": raw.get("extensions") or [],
        "start_room": raw.get("start_room"),
        "definition_path": raw.get("definition_path", "./definitions"),
        "validate": raw.get("validate") or {},
        "triggers": raw.get("triggers") or {},
    }
    return cfg.definition_roots, extras


@dataclass
class _Zone:
    """Una zona con le cartelle che la compongono (la sua e quelle di chi la estende)."""

    model: Any
    file: Path
    paths: list[Path]


def validate_content(
    roots: list[Path],
    default_language: str = "en",
    extensions: list[str] | None = None,
    start_room: int | None = None,
    inert: bool = False,
    options: ValidateOptions | dict[str, Any] | None = None,
    triggers: TriggersConfig | dict[str, Any] | None = None,
) -> Report:
    """Valida i contenuti di `roots` (nell'ordine di applicazione: l'ultimo strato vince) e ritorna il rapporto. Con `inert` (`--strict`)
    segnala anche i flag validi che il gioco non legge ancora (`flag-inert`) e le uscite verso altre zone. `options` e' la sezione
    `validate:` di `pachimud.yaml` (soglie del lint di stile, codici da ignorare), `triggers` la sezione `triggers:` (tetti dei comandi MP)."""
    opts = options if isinstance(options, ValidateOptions) else ValidateOptions.model_validate(options or {})
    try:
        trig = triggers if isinstance(triggers, TriggersConfig) else TriggersConfig.model_validate(triggers or {})
    except ValueError:  # una sezione `triggers:` sbagliata la rifiuta il server all'avvio: qui valgono i tetti predefiniti
        trig = TriggersConfig()
    previous = logging.root.manager.disable
    logging.disable(logging.WARNING)  # i loader loggano gli avvisi: qui diventano problemi del rapporto
    try:
        report = _validate(roots, default_language, extensions, start_room, inert, opts, trig)
    finally:
        logging.disable(previous)
    if opts.ignore:
        report.issues = [i for i in report.issues if i.code not in opts.ignore]
    return report


def _validate(
    roots: list[Path], default_language: str, extensions: list[str] | None, start_room: int | None, inert: bool = False, options: ValidateOptions | None = None,
    triggers: TriggersConfig | None = None,
) -> Report:
    """Il corpo di `validate_content`, con i log dei loader spenti."""
    report = Report(known_keys=frozenset(options.known_keys) if options else frozenset(), triggers=triggers or TriggersConfig())
    discover_commands()  # prima delle estensioni, come il server: l'inglese ha la precedenza sugli alias di lingua
    if extensions is not None:
        try:
            from pachimud.extensions import load_extensions  # in funzione: rompe un ciclo di import

            load_extensions(extensions)
        except Exception as exc:
            report.add(ERROR, "extension-load", f"{type(exc).__name__}: {exc}")
    with tables.trial(roots, on_error=lambda _exc: None):  # i cataloghi di tables/ degli strati validati (gli errori li da' tablecheck)
        catalogs = _check_locales(report, roots, default_language)
        _check_tables(report, roots)
        races, classes, skills = _check_definitions(report, roots, catalogs)
        tablecheck.check_tables(report, roots, {"languages": sorted(catalogs), "catalogs": catalogs, "classes": classes, "skills": skills})
        zones = _check_zones(report, roots, races, classes, skills, inert, start_room, options or ValidateOptions())
        _check_required(report, roots, skills)
        _check_texts(report, roots)
        commandcheck.check_commands(report, roots, catalogs, set(_social_names(roots)))
    if start_room is not None and start_room not in report.index.rooms and not _in_prototype_zone(zones, start_room):
        report.add(ERROR, "start-room-missing", f"start_room {start_room}: nessuna stanza con questo vnum")
    return report


def _social_names(roots: list[Path]) -> list[str]:
    """I nomi dei social (che si registrano come comandi all'avvio) di tutti gli strati; vuoto se non si leggono (l'errore lo da' `_check_tables`)."""
    try:
        return [n for name, s in load_socials(roots).items() for n in (name, *s.aliases)]
    except Exception:
        return []


def _in_prototype_zone(zones: list[_Zone], vnum: int) -> bool:
    """`vnum` e' in una zona di soli prototipi (che non ha stanze)."""
    return any(z.model.prototypes_only and z.model.bottom_vnum <= vnum <= z.model.top_vnum for z in zones)


# --- cataloghi di traduzione -----------------------------------------------------------------------------------------


def _check_locales(report: Report, roots: list[Path], default: str) -> dict[str, dict[str, str]]:
    """Carica i cataloghi e confronta le lingue (chiavi mancanti o in piu', segnaposto diversi, come `locale check`)."""

    try:
        tr = Translator.load([root / "locales" for root in roots], default)
    except Exception as exc:
        report.add(ERROR, "locale-load", f"{type(exc).__name__}: {exc}")
        return {}
    base = tr.catalogs.get(tr.default, {})
    for lang in tr.languages:
        if lang == tr.default:
            continue
        cat = tr.catalogs[lang]
        for key in sorted(base.keys() - cat.keys()):
            report.add(ERROR, "locale-missing", f"[{lang}] manca la chiave {key}", f"locales/{lang}")
        for key in sorted(cat.keys() - base.keys()):
            report.add(ERROR, "locale-extra", f"[{lang}] chiave in piu': {key}", f"locales/{lang}")
        for key in sorted(base.keys() & cat.keys()):
            if _placeholders(base[key]) != _placeholders(cat[key]):
                report.add(ERROR, "locale-placeholder", f"[{lang}] segnaposto diversi: {key}", f"locales/{lang}")
    return tr.catalogs


# --- tabelle -----------------------------------------------------------------------------------------------------------


def _check_tables(report: Report, roots: list[Path]) -> None:
    """Le tabelle di dati (punteggi, liquidi, social, forme di `polymorph self`) si leggono, strato per strato."""

    for root in roots:
        for name, loader in (
            ("ability_scores", load_ability_tables),
            ("liquids", load_liquids),
            ("progression", load_progression),
            ("socials", load_socials),
            ("polymorph", load_forms),
        ):
            try:
                loader([root])
            except Exception as exc:
                report.add(ERROR, "table-invalid", f"{name}: {type(exc).__name__}: {str(exc).splitlines()[0]}", root / "tables")
    for root in roots:
        for form in _forms(root):
            if not {"name", "level", "vnum"} <= set(form):
                report.add(ERROR, "table-invalid", f"polymorph: la forma {form!r} vuole name, level e vnum", root / "tables" / "polymorph.yaml")


def _forms(root: Path) -> list[dict[str, Any]]:
    """Le forme di `tables/polymorph.yaml` di una cartella (vuoto se il file manca o non e' un elenco)."""
    path = root / "tables" / "polymorph.yaml"
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=YamlLoader) if path.is_file() else []
    except (OSError, yaml.YAMLError):
        return []
    return [f for f in (data or []) if isinstance(f, dict)]


# --- razze, classi, skill ---------------------------------------------------------------------------------------------


def _class_tables(roots: list[Path]) -> dict[str, set[str]]:
    """Cio' che le regole delle classi nominano nelle tabelle: le colonne di `tables/poses.yaml` (l'ultima cartella che lo ha vince, come
    `pose`) e le classi con le fasce di `to_hit_bonus` in `tables/progression.yaml` (gli errori di schema li segnala il controllo delle
    tabelle)."""
    files = [r / "tables" / "poses.yaml" for r in roots if (r / "tables" / "poses.yaml").is_file()]
    poses = yaml.safe_load(files[-1].read_text(encoding="utf-8")) if files else []
    try:
        bands = set(load_progression(roots).to_hit_bonus)
    except (ValidationError, ValueError):
        bands = set()
    return {"poses": set(poses[0].get("messages", {}).get("en", {})) if poses else set(), "to_hit_bonus": bands}


def _check_class_rules(report: Report, cid: str, cls: Any, file: Path, languages: list[str], catalogs: dict[str, dict[str, str]],
                       tables: dict[str, set[str]]) -> None:
    """Le regole della classe in dati (F12.1): abilita' solo all'aperto, colonna delle pose, fasce del bonus al colpire, classe e testo
    della conversione di `faith`."""
    for skill_id in cls.outdoors_only:
        if skill_id not in OUTDOOR_SKILLS:
            report.add(WARNING, "class-outdoors-unknown", f"la classe '{cid}': outdoors_only '{skill_id}' non e' fra {', '.join(OUTDOOR_SKILLS)}", file, yaml_line(file, ("outdoors_only",)))
    if cls.poses and cls.poses not in tables["poses"]:
        report.add(ERROR, "class-poses-unknown", f"la classe '{cid}': poses '{cls.poses}' non e' una colonna di tables/poses.yaml ({', '.join(sorted(tables['poses']))})", file, yaml_line(file, ("poses",)))
    if cls.to_hit_bonus and cid not in tables["to_hit_bonus"]:
        report.add(WARNING, "class-to-hit-bands-missing", f"la classe '{cid}' ha to_hit_bonus ma tables/progression.yaml non ha to_hit_bonus.{cid}: il bonus resta 0", file, yaml_line(file, ("to_hit_bonus",)))
    if cls.faith and cls.faith.convert:
        if cls.faith.convert.to not in report.index.classes:
            report.add(ERROR, "class-unknown", f"la classe '{cid}': faith.convert.to nomina la classe '{cls.faith.convert.to}', che non e' definita", file, yaml_line(file, ("faith",)))
        for lang in languages:
            if f"fight.align.excommunicated.{cid}" not in catalogs[lang]:
                report.add(WARNING, "catalog-missing", f"[{lang}] manca la chiave fight.align.excommunicated.{cid} (la conversione di faith della classe '{cid}')", f"locales/{lang}")


def _check_class(report: Report, cid: str, cls: Any, file: Path, playable: list[Any], abbreviations: dict[str, str], seen: dict[int, str],
                 languages: list[str], catalogs: dict[str, dict[str, str]], abilities: set[str], tables: dict[str, set[str]]) -> None:
    """Una classe: sigla e index unici, almeno una razza che la ammette, nomi tradotti, capacita' (`abilities`: quelle del motore e quelle
    delle azioni delle skill), rifiuto di `memorize` e regole in dati noti."""
    from pachimud.character.classes.abilities import MEMORIZE_REFUSALS
    from pachimud.character.race.schema.loader_race import class_limit

    if cls.abbreviation and cls.abbreviation.lower() in abbreviations:
        report.add(WARNING, "class-abbreviation-duplicate", f"la classe '{cid}' ha la stessa sigla ('{cls.abbreviation}') di '{abbreviations[cls.abbreviation.lower()]}'", file, yaml_line(file, ("abbreviation",)))
    abbreviations.setdefault(cls.abbreviation.lower(), cid)
    if playable and not any(class_limit(r.class_max_level, cid) > 0 for r in playable):
        report.add(WARNING, "class-no-race", f"nessuna razza ammette la classe '{cid}': aggiungila a class_max_level delle razze", file)
    for lang in languages:
        for part in ("name", "description"):
            if f"class.{cid}.{part}" not in catalogs[lang]:
                report.add(WARNING, "catalog-missing", f"[{lang}] manca la chiave class.{cid}.{part} (il nome mostrato ai giocatori)", f"locales/{lang}")
    for ability in cls.abilities:
        if ability not in abilities:
            report.add(WARNING, "ability-unknown", f"la classe '{cid}' ha la capacita' '{ability}', che il motore non controlla (note: {', '.join(sorted(abilities))})", file, yaml_line(file, ("abilities",)))
    if cls.memorize_refusal and cls.memorize_refusal not in MEMORIZE_REFUSALS:
        report.add(ERROR, "memorize-refusal-unknown", f"la classe '{cid}': memorize_refusal '{cls.memorize_refusal}' non e' fra {', '.join(MEMORIZE_REFUSALS)}", file, yaml_line(file, ("memorize_refusal",)))
    _check_class_rules(report, cid, cls, file, languages, catalogs, tables)
    if cls.index is not None and cls.index in seen:
        report.add(ERROR, "class-index-duplicate", f"la classe '{cid}' ha lo stesso index ({cls.index}) di '{seen[cls.index]}'", file)
    elif cls.index is not None:
        seen[cls.index] = cid


def _check_class_overlay(report: Report, cid: str, cls: Any, file: Path, races: dict[str, Any], skills: dict[str, Any]) -> None:
    """Le fette di una classe (`races`, `race_choices`, `skills`): razze e skill nominate devono esistere."""
    for field in ("races", "race_choices"):
        for rid in getattr(cls, field):
            if rid != "*" and rid not in races:
                report.add(WARNING, "race-not-defined", f"classe '{cid}': {field} nomina la razza '{rid}', che non e' definita", file, yaml_line(file, (field, rid)))
    for sid in cls.skills:
        if sid not in skills:
            report.add(WARNING, "skill-not-defined", f"classe '{cid}': skills nomina la skill '{sid}', che non e' definita", file, yaml_line(file, ("skills", sid)))


def _check_race(report: Report, rid: str, race: Any, file: Path, classes: dict[str, Any], skills: dict[str, Any],
                languages: list[str], catalogs: dict[str, dict[str, str]]) -> None:
    """Una razza: nomi tradotti (se giocabile), skill e classi che nomina."""
    for lang in languages if not race.mob_only else []:
        for part in ("name", "description"):
            if f"race.{rid}.{part}" not in catalogs[lang]:
                report.add(WARNING, "catalog-missing", f"[{lang}] manca la chiave race.{rid}.{part} (il nome mostrato ai giocatori)", f"locales/{lang}")
    for sid in race.skills or []:
        if sid not in skills:
            report.add(ERROR, "skill-unknown", f"razza '{rid}': la skill '{sid}' non esiste", file, yaml_line(file, ("skills",)))
    for cid in [*race.class_max_level, *race.class_skills]:
        if cid not in classes and cid != "*":
            report.add(WARNING, "class-not-defined", f"razza '{rid}': la classe '{cid}' non e' definita", file)
    for sid in {s for per_class in race.class_skills.values() for s in per_class}:
        if sid not in skills:
            report.add(ERROR, "skill-unknown", f"razza '{rid}': class_skills nomina la skill '{sid}', che non esiste", file)


def _check_definitions(report: Report, roots: list[Path], catalogs: dict[str, dict[str, str]]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Razze, classi e skill a strati: schema, riferimenti fra loro, handler ed effetti, traduzioni dei testi."""
    languages = sorted(catalogs)
    from pachimud.character.classes.schema.loader_class import LoaderClass
    from pachimud.character.race.schema.loader_race import LoaderRace
    from pachimud.skill.schema.loader_skill import LoaderSkill

    from pachimud.character.classes.overlay import apply_race_overlay, apply_skill_overlay, load_class_overlays

    overlays = load_class_overlays(roots)
    races, race_files = _layered(report, roots, "races", "race_id", LoaderRace, overlay=lambda k, d: apply_race_overlay(k, d, overlays))
    all_classes, class_files = _layered(report, roots, "classes", "class_id", LoaderClass)
    all_skills, skill_files = _layered(report, roots, "skills", "skill_id", LoaderSkill, skip_dotted=True, overlay=lambda k, d: apply_skill_overlay(k, d, overlays))
    classes = {k: v for k, v in all_classes.items() if not v.disabled}
    skills = {k: v for k, v in all_skills.items() if not v.disabled}
    report.index.races, report.index.classes, report.index.skills = set(races), set(classes), set(skills)
    report.index.abbreviations = {c.abbreviation.lower() for c in classes.values() if c.abbreviation}

    seen: dict[int, str] = {}
    abbreviations: dict[str, str] = {}
    playable = [r for r in races.values() if not r.mob_only]
    abilities: set[str] = set(ABILITIES) | {s.action.ability for s in skills.values() if s.action and s.action.ability}
    report.index.actions = {sid for sid, s in skills.items() if s.action}
    tables = _class_tables(roots)
    for cid, cls in classes.items():
        _check_class(report, cid, cls, class_files[cid], playable, abbreviations, seen, languages, catalogs, abilities, tables)
        _check_class_overlay(report, cid, cls, class_files[cid], races, skills)
    for rid, race in races.items():
        _check_race(report, rid, race, race_files[rid], classes, skills, languages, catalogs)
    for sid, skill in skills.items():
        _check_skill(report, sid, skill, skill_files[sid], classes, languages)
        if skill.action:
            _check_action(report, sid, skill, skill_files[sid], set(classes), skills, catalogs)
    _check_skill_translations(report, roots, skills)
    return races, classes, skills


def _check_skill(report: Report, sid: str, skill: Any, file: Path, classes: dict[str, Any], languages: list[str]) -> None:
    """Handler, effetti, classi e traduzioni di una skill."""

    for cid in skill.levels:
        if cid not in classes:
            report.add(WARNING, "class-not-defined", f"skill '{sid}': levels nomina la classe '{cid}', che non e' definita", file, yaml_line(file, ("levels", cid)))
    func = resolve_handler(skill.handler) if skill.handler else None
    if skill.handler and func is None:
        report.add(ERROR, "handler-missing", f"skill '{sid}': l'handler '{skill.handler}' non esiste", file, yaml_line(file, ("handler",)))
    for key in _handler_message_keys(func):
        if skill.message(key) is None:
            report.add(WARNING, "handler-message-missing", f"skill '{sid}': l'handler '{skill.handler}' usa il messaggio '{key}' che 'messages:' non ha", file, yaml_line(file, ("messages",)))
    if skill.object_handler and not _object_handler_exists(skill.object_handler, _OBJECT_HANDLERS):
        report.add(ERROR, "handler-missing", f"skill '{sid}': l'object_handler '{skill.object_handler}' non esiste", file, yaml_line(file, ("object_handler",)))
    for i, effect in enumerate(skill.effects):
        if effect.get("type") not in EFFECT_TYPES:
            report.add(ERROR, "effect-unknown", f"skill '{sid}': effetto '{effect.get('type')}' sconosciuto", file, yaml_line(file, ("effects", i)))
            continue
        _check_effect(report, sid, i, effect, file)
    if len(languages) > 1:
        for lang in languages:
            missing = [k for k, v in skill.messages.items() if isinstance(v, dict) and lang not in v]
            if missing:
                report.add(WARNING, "translation-missing", f"skill '{sid}': in {lang} mancano {len(missing)} testi ({', '.join(missing[:4])}{'...' if len(missing) > 4 else ''})", file, yaml_line(file, ("messages",)))


def _check_action(report: Report, sid: str, skill: Any, file: Path, classes: set[str], skills: dict[str, Any], catalogs: dict[str, dict[str, str]]) -> None:
    """`action:` di una skill (`skill/actions.py`): formule che si leggono e nomi che sono fatti dell'azione o classi (`action-invalid`), testi
    dei passi `message`, dei `say` dei controlli e di `no_target`/`self_target` (`action-message-missing`)."""
    from pachimud.skill.actions import is_fact  # in funzione: importa i moduli dei comandi, gia' scoperti da `_validate`

    action = skill.action
    formulas: list[tuple[tuple[Any, ...], str | int]] = [(("roll",), action.roll), *((("checks", i, "if"), c.if_) for i, c in enumerate(action.checks))]
    for branch in ("before", "success", "failure"):
        for i, step in enumerate(getattr(action, branch)):
            formulas += [((branch, i, name), value) for name in ("if", "amount", "pulses", "duration")
                         if (value := getattr(step, "if_" if name == "if" else name)) is not None]
            if step.type == "message" and all(skill.message(f"{part}.{step.key}") is None for part in ("player", "target", "room")):
                report.add(ERROR, "action-message-missing", f"skill '{sid}': il passo message '{step.key}' non ha testi (player.{step.key}, target.{step.key} o room.{step.key} in messages:)", file, yaml_line(file, ("action", branch, i)))
    for loc, formula in formulas:
        try:
            unknown = {n for n in variables(formula) if not is_fact(n)} - classes
        except (ValueError, SyntaxError) as exc:
            report.add(ERROR, "action-invalid", f"skill '{sid}': la formula '{formula}' non e' valida ({exc})", file, yaml_line(file, ("action", *loc)))
            continue
        if unknown:
            report.add(ERROR, "action-invalid", f"skill '{sid}': la formula '{formula}' usa {', '.join(sorted(unknown))}: non sono fatti dell'azione ne' classi", file, yaml_line(file, ("action", *loc)))
    says = [(("checks", i, "say"), f"del controllo {i}", c.say) for i, c in enumerate(action.checks)]
    says += [((name,), f"di {name}", key) for name in ("no_target", "self_target") if (key := getattr(action, name))]
    for loc, what, say in says:
        other, _, key = say.removeprefix("skill:").partition(".") if say.startswith("skill:") else ("", "", "")
        missing = ([] if other in skills and skills[other].message(key) is not None else ["messages:"]) if other else [lang for lang, catalog in catalogs.items() if say not in catalog]
        if missing:
            report.add(ERROR, "action-message-missing", f"skill '{sid}': il testo '{say}' {what} non c'e' ({', '.join(missing)})", file, yaml_line(file, ("action", *loc)))


_HANDLER_KEY = re.compile(r"""\b(?:tell|echo_room|_tell|_room)\(\s*skill\s*,\s*["']([\w.]+)["']""")


def _handler_message_keys(func: Any) -> list[str]:
    """Le chiavi di messaggio fisse che il sorgente di un handler passa a `tell(skill, "chiave", ...)`/`echo_room` (non si vedono quelle calcolate)."""
    try:
        return sorted(set(_HANDLER_KEY.findall(inspect.getsource(func)))) if func is not None else []
    except (OSError, TypeError):
        return []


def _check_effect(report: Report, sid: str, i: int, effect: dict[str, Any], file: Path) -> None:
    """`effect-invalid`: chiavi obbligatorie mancanti (un refuso come `amout` e' un `amount` mancante), `restore` su una statistica che non
    c'e', formule che non si leggono (`skill/expr.py`)."""

    where = f"skill '{sid}': effetto {i} ({effect['type']})"
    for key in EFFECT_REQUIRED.get(effect["type"], ()):
        if key not in effect:
            report.add(ERROR, "effect-invalid", f"{where}: manca '{key}'", file, yaml_line(file, ("effects", i)))
    if effect["type"] == "restore" and effect.get("stat") not in ("mana", "move"):
        report.add(ERROR, "effect-invalid", f"{where}: 'stat' deve essere mana o move", file, yaml_line(file, ("effects", i, "stat")))
    for key in EFFECT_FORMULAS:
        if key in effect:
            try:
                evaluate(effect[key], level=10, strength=10)
            except (ValueError, SyntaxError, TypeError, ZeroDivisionError) as exc:
                report.add(ERROR, "effect-invalid", f"{where}: la formula '{key}: {effect[key]}' non e' valida ({exc})", file, yaml_line(file, ("effects", i, key)))


def _object_handler_exists(ref: str, registered: dict[str, Any]) -> bool:
    """L'`object_handler` e' registrato o indicato da `pacchetto.modulo:funzione` importabile."""

    if ref in registered:
        return True
    module, _, attr = ref.partition(":")
    try:
        return bool(attr) and hasattr(import_module(module), attr)
    except ImportError:
        return False


def _check_skill_translations(report: Report, roots: list[Path], skills: dict[str, Any]) -> None:
    """I file di sole traduzioni `skills/<id>.<lingua>.yaml`: una skill o una chiave sconosciuta e' un refuso."""
    for root in roots:
        for path in sorted((root / "skills").glob("*.*.yaml")):
            skill_id, _, _lang = path.name.removesuffix(".yaml").rpartition(".")
            try:
                data = yaml.load(path.read_text(encoding="utf-8"), Loader=YamlLoader) or {}
            except (OSError, yaml.YAMLError) as exc:
                _exception_issue(report, path, exc)
                continue
            skill = skills.get(skill_id)
            if skill is None:
                report.add(WARNING, "translation-orphan", f"la skill '{skill_id}' non esiste", path)
                continue
            for key in (data.get("messages") or {}) if isinstance(data, dict) else {}:
                if key not in skill.messages:
                    report.add(WARNING, "translation-orphan", f"la skill '{skill_id}' non ha il testo '{key}'", path, yaml_line(path, ("messages", key)))


# --- zone --------------------------------------------------------------------------------------------------------------


class VirtualRooms(dict[int, Any]):
    """Le stanze lette da `validate` (vnum -> (zona, file, indice, prototipo)): `in` dice di si' anche per i vnum che un'estensione crea da se' (le celle della wild:
    predicati `fn(vnum) -> bool` in `virtual`, registrati dal controllo del file); iterandole e con `get` restano solo quelle vere."""

    def __init__(self) -> None:
        super().__init__()
        self.virtual: list[Callable[[int], bool]] = []
        self.mobs: dict[int, Any] = {}
        """I prototipi dei mob letti: servono ai controlli dei file che creano stanze."""

    def __contains__(self, vnum: object) -> bool:
        return dict.__contains__(self, vnum) or (isinstance(vnum, int) and any(is_cell(vnum) for is_cell in self.virtual))


@dataclass
class _Scan:
    """Cio' che si legge dai file delle zone: prototipi (vnum -> (zona, file, posizione, prototipo)) ed elenchi di file da controllare."""

    rooms: VirtualRooms = field(default_factory=VirtualRooms)
    mobs: dict[int, tuple[Any, Path, int]] = field(default_factory=dict)
    objects: dict[int, tuple[Any, Path, int]] = field(default_factory=dict)
    resets: list[tuple[Any, Path]] = field(default_factory=list)
    quest_files: list[tuple[Any, Path]] = field(default_factory=list)
    program_files: list[tuple[Any, Path]] = field(default_factory=list)
    transport_files: list[tuple[Any, Path]] = field(default_factory=list)
    extra_files: dict[str, list[tuple[Any, Path, Any]]] = field(default_factory=dict)
    """I file di zona registrati da estensioni (`zone_file`): prefisso -> (dati, percorso, zona)."""


def _load_zone_defs(report: Report, roots: list[Path]) -> list[_Zone]:
    """Le zone di tutti gli strati (`zone.yaml`): le disabilitate escono, `extends_zone` aggiunge cartelle alla zona estesa, a pari vnum vale l'ultima."""
    from pachimud.zone.schema.loader_zone import LoaderZone

    zones: dict[int, _Zone] = {}
    for root in roots:
        for zone_file in sorted((root / "zones").rglob("zone.yaml")):
            zone = _load(report, zone_file, LoaderZone)
            if zone is None:
                continue
            if zone.enabled is False:
                zones.pop(zone.vnum, None)
                continue
            if zone.extends_zone is not None:
                if (base := zones.get(zone.extends_zone)) is None:
                    report.add(ERROR, "zone-extends-missing", f"extends_zone {zone.extends_zone}: nessuna zona con questo vnum negli strati precedenti", zone_file, yaml_line(zone_file, ("extends_zone",)))
                else:
                    base.paths.append(zone_file.parent)
                continue
            if zone.vnum in zones:
                report.add(WARNING, "zone-vnum-collision", f"la zona {zone.vnum} ('{zone.zone_id}') sostituisce quella gia' definita in {zones[zone.vnum].file}", zone_file, yaml_line(zone_file, ("vnum",)))
            zones[zone.vnum] = _Zone(zone, zone_file, [zone_file.parent])
    return list(zones.values())


def _index_zones(report: Report, items: list[_Zone]) -> None:
    """Riempie l'indice delle zone e avvisa se gli intervalli di vnum di due zone si sovrappongono."""
    index = report.index
    for z in items:
        index.zones[z.model.vnum] = z.model.zone_id
        if not z.model.prototypes_only:
            index.zone_ranges.append((z.model.bottom_vnum, z.model.top_vnum, z.model.zone_id))
    for a, b in ((a, b) for i, a in enumerate(index.zone_ranges) for b in index.zone_ranges[i + 1 :]):
        if a[0] <= b[1] and b[0] <= a[1]:
            report.add(WARNING, "zone-range-overlap", f"le zone '{a[2]}' ({a[0]}-{a[1]}) e '{b[2]}' ({b[0]}-{b[1]}) hanno vnum in comune")


def _scan_prototypes(report: Report, z: _Zone, path: Path, local: dict[str, dict[int, Path]], scan: _Scan) -> None:
    """Stanze, mob e oggetti (`room*`, `mob*`, `obj*`) di una cartella della zona; avvisa dei vnum duplicati."""
    from pachimud.mob.schema.loader_mob import LoaderMobsFile
    from pachimud.object.schema.loader_object import LoaderObjectsFile
    from pachimud.zone.room.schema.loader_room import LoaderRoomsFile

    patterns = (("room*.yaml", LoaderRoomsFile, "rooms", "stanza", scan.rooms), ("mob*.yaml", LoaderMobsFile, "mobs", "mob", scan.mobs), ("obj*.yaml", LoaderObjectsFile, "objects", "oggetto", scan.objects))
    for pattern, model, attr, kind, store in patterns:
        for file in sorted(path.rglob(pattern)):
            if z.model.prototypes_only and kind == "stanza":
                report.add(WARNING, "prototypes-only-rooms", f"la zona '{z.model.zone_id}' e' di soli prototipi: le stanze non si caricano", file)
                continue
            data = _load(report, file, model)
            for i, proto in enumerate(getattr(data, attr, None) or []):
                if proto.vnum in local[kind]:
                    report.add(WARNING, "vnum-duplicate", f"{kind} {proto.vnum} gia' definita in {local[kind][proto.vnum]}: vale l'ultima", file, yaml_line(file, (attr, i, "vnum")))
                elif proto.vnum in store:
                    report.add(WARNING, "vnum-duplicate", f"{kind} {proto.vnum} gia' definita nella zona '{store[proto.vnum][0].zone_id}' ({store[proto.vnum][1]}): vale l'ultima", file, yaml_line(file, (attr, i, "vnum")))
                local[kind][proto.vnum] = file
                store[proto.vnum] = (z.model, file, i, proto)  # type: ignore[assignment]


def _scan_other_files(report: Report, z: _Zone, path: Path, scan: _Scan) -> None:
    """Reset, quest, trasporti, invasioni e wild di una cartella della zona, e i file che la zona non legge."""
    from pachimud.quest.schema import LoaderQuestsFile
    from pachimud.transport.schema import LoaderTransportsFile
    from pachimud.trigger.schema import ProgramsFile
    from pachimud.zone.schema.loader_zone import LoaderResetFile

    if not z.model.prototypes_only:
        for file in sorted(path.rglob("reset*.yaml")):
            if (data := _load(report, file, LoaderResetFile)) is not None:
                scan.resets.append((data, file))
    for file in sorted(path.rglob("quest*.yaml")):
        if (qdata := _load(report, file, LoaderQuestsFile)) is not None:
            scan.quest_files.append((qdata, file))
    for file in sorted(path.rglob("program*.yaml")):
        if (pdata := _load(report, file, ProgramsFile)) is not None:
            scan.program_files.append((pdata, file))
    for file in sorted(path.rglob("transport*.yaml")):
        if (tdata := _load(report, file, LoaderTransportsFile)) is not None:
            scan.transport_files.append((tdata, file))
    for kind in ZONE_FILES.values():
        for file in sorted(path.rglob(f"{kind.prefix}*.yaml")):
            if (xdata := _load(report, file, kind.model)) is not None:
                scan.extra_files.setdefault(kind.prefix, []).append((xdata, file, z.model))
    for file in sorted(path.glob("*.yaml")):
        if not file.name.startswith(("room", "mob", "obj", "reset", "quest", "program", "transport", *ZONE_FILES)) and file.name != "zone.yaml":
            names = "/".join(f"{x}*" for x in ("room", "mob", "obj", "quest", "program", "reset", "transport", *ZONE_FILES))
            report.add(WARNING, "file-not-loaded", f"il nome non e' {names}/zone.yaml: la zona non lo legge", file)


def _scan_zone(report: Report, z: _Zone, scan: _Scan) -> None:
    """Legge tutte le cartelle di una zona; una zona di stanze senza stanze ne' wild e' sospetta."""
    local: dict[str, dict[int, Path]] = {"stanza": {}, "mob": {}, "oggetto": {}}
    for path in z.paths:
        _scan_prototypes(report, z, path, local, scan)
        _scan_other_files(report, z, path, scan)
    if not z.model.prototypes_only and not local["stanza"] and not any(w[2] is z.model for k in ZONE_FILES.values() if k.provides_rooms for w in scan.extra_files.get(k.prefix, [])):
        report.add(WARNING, "zone-no-rooms", f"la zona '{z.model.zone_id}' non ha stanze (room*.yaml)", z.file)


def _check_zones(
    report: Report, roots: list[Path], races: Any, classes: Any, skills: Any, inert: bool = False, start_room: int | None = None, options: ValidateOptions | None = None
) -> list[_Zone]:
    """Zone, stanze, mob, oggetti e reset: schema, vnum duplicati e riferimenti incrociati."""
    items = _load_zone_defs(report, roots)
    _index_zones(report, items)
    scan = _Scan()
    for z in items:
        _scan_zone(report, z, scan)
    rooms, mobs, objects, resets = scan.rooms, scan.mobs, scan.objects, scan.resets
    index = report.index
    index.rooms = {v: str(t[1]) for v, t in rooms.items()}
    index.mobs = {v: str(t[1]) for v, t in mobs.items()}
    index.objects = {v: str(t[1]) for v, t in objects.items()}

    rooms.mobs = mobs
    for kind in ZONE_FILES.values():
        if kind.provides_rooms and kind.check is not None:
            kind.check(report, scan.extra_files.get(kind.prefix, []), rooms)  # prima di `_check_rooms`: registra le celle come stanze
    _check_rooms(report, rooms, objects, items)
    _check_mobs(report, mobs, objects, rooms, races, classes, skills)
    _check_objects(report, objects, skills)
    quests = questcheck.check_quests(report, scan.quest_files, mobs, objects, rooms, classes)
    transportcheck.check_transports(report, scan.transport_files, rooms)
    for kind in ZONE_FILES.values():
        if kind.check is not None and not kind.provides_rooms:
            kind.check(report, scan.extra_files.get(kind.prefix, []), mobs, objects, rooms)
    stablecheck.check_stables(report, mobs, quests)
    programs = _check_programs(report, scan.program_files, races, classes, {"room": rooms, "mob": mobs, "object": objects, "quest": quests or {}})
    _check_all_triggers(report, mobs, objects, rooms, races, classes, quests, programs)
    _check_flags(report, rooms, mobs, objects, inert, classes)
    _check_specs(report, rooms, mobs, objects, inert)
    _check_values(report, mobs, objects)
    _check_resets(report, resets, rooms, mobs, objects)
    _check_shops(report, mobs, resets)
    forms = [f for root in roots for f in _forms(root)]
    zonecheck.check_exits(report, rooms, strict=inert)
    zonecheck.check_reachability(report, rooms, start_room)
    zonecheck.check_loaded(report, mobs, objects, resets, skills, forms)
    zonecheck.check_reset_limits(report, resets)
    report.summary = summary.build_summary(rooms, mobs, objects)
    style.check_style(report, rooms, mobs, objects, (options or ValidateOptions()).style)
    return items


def _check_rooms(report: Report, rooms: dict[int, Any], objects: dict[int, Any], zones: list[_Zone]) -> None:
    """Uscite verso stanze che esistono, chiavi che esistono, stanze dentro l'intervallo della loro zona."""
    for vnum, (zone, file, i, room) in rooms.items():
        if not zone.bottom_vnum <= vnum <= zone.top_vnum:
            report.add(WARNING, "room-out-of-range", f"stanza {vnum} fuori da {zone.bottom_vnum}-{zone.top_vnum} della zona '{zone.zone_id}': il gioco non la trova per vnum", file, yaml_line(file, ("rooms", i, "vnum")))
        if room.teleport is not None and room.teleport.room not in rooms:
            report.add(ERROR, "teleport-target-missing", f"stanza {vnum}, teletrasporto: la stanza {room.teleport.room} non esiste", file, yaml_line(file, ("rooms", i, "teleport", "room")))
        for direction, ex in room.exits.items():
            if ex.target_vnum is not None and ex.target_vnum not in rooms:
                report.add(ERROR, "exit-target-missing", f"stanza {vnum}, uscita {direction.lower()}: la stanza {ex.target_vnum} non esiste", file, yaml_line(file, ("rooms", i, "exits", direction.lower(), "target_vnum")))
            if ex.key_vnum not in (None, -1) and ex.key_vnum not in objects:
                report.add(WARNING, "key-missing", f"stanza {vnum}, uscita {direction.lower()}: la chiave {ex.key_vnum} non e' un oggetto definito", file, yaml_line(file, ("rooms", i, "exits", direction.lower(), "key_vnum")))


def _check_mobs(report: Report, mobs: dict[int, Any], objects: dict[int, Any], rooms: dict[int, Any], races: Any, classes: Any, skills: Any) -> None:
    """Razza, classe, maestro e negozio di ogni mob."""
    from pachimud.shop.handlers import resolve_handler  # in funzione: rompe un ciclo di import

    for vnum, (_zone, file, i, mob) in mobs.items():
        where = f"mob {vnum}"

        def at(*key: Any) -> int | None:
            return yaml_line(file, ("mobs", i, *key))

        if mob.race_id and mob.race_id not in races:
            report.add(ERROR, "race-unknown", f"{where}: la razza '{mob.race_id}' non esiste", file, at("race_id"))
        if mob.class_id and mob.class_id not in classes:
            report.add(ERROR, "class-unknown", f"{where}: la classe '{mob.class_id}' non esiste", file, at("class_id"))
        for cid in mob.teaches_class_ids or []:
            if cid not in classes:
                report.add(ERROR, "class-unknown", f"{where}: teaches_class_ids nomina la classe '{cid}', che non esiste", file, at("teaches_class_ids"))
        for sid in [*(mob.teaches_skill_ids or []), *([mob.debuff_skill_id] if mob.debuff_skill_id else [])]:
            if sid not in skills:
                report.add(ERROR, "skill-unknown", f"{where}: la skill '{sid}' non esiste", file, at("teaches_skill_ids"))
        for name in mob.breath:
            if name not in known_breaths():
                report.add(ERROR, "breath-unknown", f"{where}: il soffio '{name}' non e' registrato", file, at("breath"))
        if mob.shop is not None:
            for ovnum in mob.shop.produces:
                if ovnum not in objects:
                    report.add(ERROR, "shop-object-missing", f"{where}: il negozio vende l'oggetto {ovnum}, che non esiste", file, at("shop", "produces"))
            if mob.shop.room is not None and mob.shop.room not in rooms:
                report.add(ERROR, "shop-room-missing", f"{where}: la stanza del negozio {mob.shop.room} non esiste", file, at("shop", "room"))
            if mob.shop.handler and resolve_handler(mob.shop.handler) is None:
                report.add(ERROR, "handler-missing", f"{where}: l'handler del negozio '{mob.shop.handler}' non esiste", file, at("shop", "handler"))


def _check_programs(report: Report, files: list[tuple[Any, Path]], races: Any, classes: Any, forms: dict[str, dict[Any, Any]]) -> dict[str, Any]:
    """I programmi dei `program*.yaml` (`mpcall`): id unici e azioni valide (come per un mob: l'id del possessore si sa solo in gioco)."""
    found: dict[str, Any] = {}
    for data, file in files:
        for i, program in enumerate(data.programs):
            if program.id in found:
                report.add(ERROR, "trigger-id-duplicate", f"programma '{program.id}': l'id e' gia' usato", file, yaml_line(file, ("programs", i, "id")))
            found[program.id] = program
    for data, file in files:
        for i, program in enumerate(data.programs):
            _check_actions(report, f"programma {program.id}", "mob", program.actions, file, lambda *k, i=i, file=file: yaml_line(file, ("programs", i, *k)),
                           ("actions",), races, classes, {**forms, "call": found})
    return found


def _check_all_triggers(report: Report, mobs: dict[int, Any], objects: dict[int, Any], rooms: dict[int, Any], races: Any, classes: Any,
                        quests: dict[str, Any] | None = None, programs: dict[str, Any] | None = None) -> None:
    """I trigger di mob, oggetti e stanze: comandi, variabili e condizioni (il tipo e l'argomento li controlla lo schema)."""
    for kind, key, table in (("mob", "mobs", mobs), ("object", "objects", objects), ("room", "rooms", rooms)):
        for vnum, (_zone, file, i, owner) in table.items():
            field_ = "scripts" if kind == "object" else "triggers"
            if getattr(owner, field_, None):
                _check_triggers(report, f"{kind} {vnum}", kind, owner, file, lambda *k, i=i, key=key, file=file: yaml_line(file, (key, i, *k)), races, classes, field_,
                                forms={"room": rooms, "mob": mobs, "object": objects, "quest": quests or {}, "program": programs or {}})


def _check_actions(report: Report, where: str, kind: str, actions: list[Any], file: Path, at: Any, path: tuple[Any, ...], races: Any, classes: Any,
                   forms: dict[str, dict[Any, Any]]) -> None:
    """Comandi, variabili e condizioni di una lista di azioni (anche dentro gli `if`)."""

    discover_commands()
    for k, action in enumerate(actions):
        here = (*path, k)
        if isinstance(action, IfBlock):
            def check_condition(c: Condition, loc: tuple[Any, ...]) -> None:
                """Chiavi, confronti, razze e classi di una condizione e, ricorsivamente, delle alternative di `or`."""
                for extra in sorted(set(c.model_extra or {}) - set(CONDITIONS)):  # le condizioni scritte in Python si riconoscono
                    report.add(ERROR, "trigger-condition-unknown", f"{where}: la condizione '{extra}' non esiste", file, at(*loc))
                for field_, value in (("level", c.level), ("hp", c.hp), ("time", c.time), ("vnum", c.vnum), ("inroom", c.inroom), ("position", c.position),
                                      ("gold", c.gold), ("mana", c.mana), ("move", c.move), ("hit_points", c.hit_points)):
                    if value is not None and not CMP.fullmatch(str(value)):
                        report.add(ERROR, "trigger-condition-invalid", f"{where}: '{field_}: {value}' non e' un numero o un confronto (es. '>= 10')", file, at(*loc, field_))
                if c.time is not None and (m := CMP.fullmatch(str(c.time))) and not 0 <= int(m[2]) <= 23:
                    report.add(ERROR, "trigger-condition-invalid", f"{where}: 'time: {c.time}' deve essere un'ora tra 0 e 23", file, at(*loc, "time"))
                if c.has_effect and c.has_effect.upper() not in AffectedByFlags.__members__:
                    report.add(WARNING, "trigger-effect-unknown", f"{where}: l'effetto '{c.has_effect}' non e' tra quelli noti (AffectedByFlags)", file, at(*loc, "has_effect"))
                if c.race and c.race not in races:
                    report.add(ERROR, "race-unknown", f"{where}: la razza '{c.race}' dell'if non esiste", file, at(*loc, "race"))
                if c.class_ and c.class_ not in classes:
                    report.add(ERROR, "class-unknown", f"{where}: la classe '{c.class_}' dell'if non esiste", file, at(*loc, "class"))
                _check_functions(report, where, c, file, at, loc, forms, classes)
                for qid, want in (c.quest or {}).items():
                    if forms.get("quest") is not None and qid not in forms["quest"]:
                        report.add(ERROR, "trigger-quest-missing", f"{where}: quest: la quest '{qid}' non esiste", file, at(*loc, "quest", qid))
                    if str(want).strip().lower() not in ("none", "active", "ready", "done"):
                        report.add(ERROR, "trigger-condition-invalid", f"{where}: 'quest: {qid}: {want}' non e' uno stato (none, active, ready, done)", file, at(*loc, "quest", qid))
                for var_name in c.var or {}:
                    if not re.fullmatch(r"\w+", var_name):
                        report.add(ERROR, "trigger-condition-invalid", f"{where}: 'var: {var_name}' non e' un nome di variabile valido", file, at(*loc, "var"))
                if kind != "mob" and c.who == "i":
                    report.add(ERROR, "trigger-condition-invalid", f"{where}: 'who: i' vale solo per i mob", file, at(*loc, "who"))

                for j, alt in enumerate(c.or_ or []):
                    check_condition(alt, (*loc, "or", j))

            c = action.if_
            check_condition(c, (*here, "if"))
            _check_actions(report, where, kind, action.then, file, at, (*here, "then"), races, classes, forms)
            _check_actions(report, where, kind, action.else_, file, at, (*here, "else"), races, classes, forms)
            continue
        name = action.split()[0] if action.split() else ""
        if name not in ROOM_VERBS and name not in ACTIONS and (name not in MP_VERBS or (kind != "mob" and name in MOB_ONLY_MP)) and (kind != "mob" or name not in COMMANDS):
            why = "esiste" if kind == "mob" else "e' ammesso (oggetti e stanze hanno mpecho*, mpasound, mpload, mppurge, mptransfer, mpat, mpset, mpunset, mpadd, mpdamage, mpheal, mpgiveexp, mpgivemoney, mpopen, mpclose, mpaggressive, mpposition, block)"
            report.add(ERROR, "trigger-command-unknown", f"{where}: il comando '{name}' non {why}", file, at(*here))
        elif name in MP_VERBS:
            _check_mp(report, where, name, action.split()[1:], forms, file, at(*here), COMMANDS, kind)
            if name == "mpdelay" and len(action.split()) > 2:  # l'azione dentro l'attesa e' un'azione come le altre
                _check_actions(report, where, kind, [" ".join(action.split()[2:])], file, lambda *_k, here=here: at(*here), (), races, classes, forms)
        for var in re.findall(r"\$(.)", VAR_REF.sub("", action)):
            if var not in VARIABLES:
                report.add(ERROR, "trigger-variable-unknown", f"{where}: la variabile '${var}' non esiste", file, at(*here))


def _fn_numbers(c: Any, bad: Callable[..., None]) -> None:
    """Chiavi numeriche di una condizione: devono essere un numero o un confronto (`>= 3`); `objtype` anche un tipo di oggetto."""
    from pachimud.trigger import functions as fn
    from pachimud.trigger.engine import CMP

    for key in (*fn.NUMBER_KEYS[:-1], *fn.CHAR_NUMBER_KEYS):
        value = getattr(c, key)
        if value is not None and not CMP.fullmatch(str(value)):
            bad(key, f"'{value}' non e' un numero o un confronto (es. '>= 3')")
    if c.objtype is not None and not (CMP.fullmatch(str(c.objtype)) or fn.object_type_name(str(c.objtype))):
        bad("objtype", f"'{c.objtype}' non e' un tipo di oggetto (ObjectType, 'arma', 'armatura' o un numero)")


def _fn_counts(report: Report, where: str, c: Any, file: Path, at: Any, loc: tuple[Any, ...], forms: dict[str, dict[Any, Any]], bad: Callable[..., None]) -> None:
    """Le chiavi `vnum: confronto` (`mobexists`, `objexists`, `otypehere`...): confronto valido e vnum (o tipo) esistente."""
    from pachimud.trigger import functions as fn
    from pachimud.trigger.engine import CMP

    for key in fn.COUNT_KEYS:
        for arg, expr in (getattr(c, key) or {}).items():
            if not CMP.fullmatch(str(expr)):
                bad(key, f"'{expr}' non e' un numero o un confronto (es. '> 0')", arg)
            if key in fn.TYPE_KEYS:
                if fn.object_type_name(str(arg)) is None:
                    bad(key, f"'{arg}' non e' un tipo di oggetto (ObjectType, 'arma', 'armatura' o un numero)", arg)
            elif not str(arg).isdigit():
                bad(key, f"'{arg}' non e' un vnum", arg)
            elif key == "mobexists" or key == "mobinroom":
                if forms.get("mob") and int(arg) not in forms["mob"]:
                    report.add(ERROR, "trigger-mob-missing", f"{where}: {key}: il mob {arg} non esiste", file, at(*loc, key, arg))
            elif forms.get("object") and int(arg) not in forms["object"]:
                report.add(ERROR, "trigger-object-missing", f"{where}: {key}: l'oggetto {arg} non esiste", file, at(*loc, key, arg))


def _fn_names(report: Report, where: str, c: Any, file: Path, at: Any, loc: tuple[Any, ...], classes: Any, bad: Callable[..., None]) -> None:
    """`stat`, tipi di danno (`isresistant`...), classe di `hasmonoclass` e vnum di `isholding`/`iswearing`."""
    from pachimud.trigger import functions as fn
    from pachimud.trigger.engine import CMP

    for short, expr in (c.stat or {}).items():
        if not CMP.fullmatch(str(expr)):
            bad("stat", f"'{expr}' non e' un numero o un confronto (es. '> 15')", short)
    for key in ("isresistant", "isimmune", "issusceptible"):
        value = getattr(c, key)
        if value is not None and fn.damage_flag(str(value)) is None and not (key == "isimmune" and str(value).strip().upper().replace(" ", "_") in (*fn.WEAPON_IMMUNITY, "BLOCCO")):
            bad(key, f"'{value}' non e' un tipo di danno noto (FUOCO, FREDDO, ELETTRICITA, ENERGIA, VELENO, ACIDO, RISUCCHIO, ARMI_SMUSSATE, ARMI_DA_TAGLIO, "
                     "ARMI_A_PUNTA, INCANTARE, o un nome di ResistanceFlags)")
    numbers = fn.class_numbers(None)
    if c.hasmonoclass is not None and str(c.hasmonoclass).strip().lower() not in {*map(str, numbers), *numbers.values(), *classes} \
            and not str(c.hasmonoclass).strip().isdigit():  # un numero oltre il 10 e' l'index di una classe di un pacchetto
        report.add(WARNING, "class-unknown", f"{where}: hasmonoclass: '{c.hasmonoclass}' non e' un numero di classe ne' un id noto", file, at(*loc, "hasmonoclass"))
    for key in ("isholding", "iswearing"):
        if getattr(c, key) is not None and not str(getattr(c, key)).isdigit():
            bad(key, f"'{getattr(c, key)}' non e' un vnum")
    if c.hasslotfilled is not None and str(c.hasslotfilled).strip().upper() not in ObjectWearPosition.__members__:
        bad("hasslotfilled", f"'{c.hasslotfilled}' non e' una posizione (ObjectWearPosition: {', '.join(ObjectWearPosition.__members__)})")
    for name in c.opened or {}:
        if name.strip().lower() not in fn.DIRECTIONS:
            bad("opened", f"'{name}' non e' una direzione (nord, est, sud, ovest, alto, basso o l'inglese)", name)
    for field_, expr in (c.objval or {}).items():
        if not CMP.fullmatch(str(expr)):
            bad("objval", f"'{expr}' non e' un numero o un confronto (es. '>= 2')", field_)
    for name in c.pvar or {}:
        if not re.fullmatch(r"\w+", name):
            bad("pvar", f"'{name}' non e' un nome di variabile valido", name)


def _check_functions(report: Report, where: str, c: Any, file: Path, at: Any, loc: tuple[Any, ...], forms: dict[str, dict[Any, Any]], classes: Any) -> None:
    """Le funzioni di verifica di MUDProg di una condizione (`trigger/functions.py`): confronti, argomenti, tipi e vnum esistenti."""

    def bad(key: str, why: str, *sub: Any) -> None:
        report.add(ERROR, "trigger-condition-invalid", f"{where}: '{key}': {why}", file, at(*loc, key, *sub))

    _fn_numbers(c, bad)
    _fn_counts(report, where, c, file, at, loc, forms, bad)
    _fn_names(report, where, c, file, at, loc, classes, bad)


DYNAMIC_ARG = re.compile(r"\$\{\w+\}|\$.")
"""Una variabile in un argomento di un comando MP (`${nome}` o `$x`): il valore si sa solo in gioco."""


def _check_mp(report: Report, where: str, name: str, args: list[str], tables: dict[str, dict[Any, Any]], file: Path, line: int | None, commands: Any,
              kind: str = "mob") -> None:
    """Un comando MP: sintassi, vnum esistenti (stanza, mob, oggetto) e comando interno di `mpat`/`mpforce`."""

    err, refs = mpcommands.parse(name, args)
    if err == f"uso: {mpcommands.USAGE[name]}" and (dynamic := {DYNAMIC_ARG.sub("1", a) for a in args if "$" in a}):
        # `${var}` e `$x` diventano testo solo in gioco (`expand` prima di `parse`): qui valgono come un numero qualunque, e i vnum che
        # ne vengono non si cercano. shortcut: dove serve una parola (`gmul`, `mob|obj`, `give`...) una variabile resta un errore.
        err, refs = mpcommands.parse(name, [DYNAMIC_ARG.sub("1", a) for a in args])
        refs = [r for r in refs if str(r[1]) not in dynamic]
    args = mpcommands.normalize(name, args)
    if err:
        report.add(ERROR, "trigger-command-invalid", f"{where}: {name}: {err}", file, line)
        return
    for ref_kind, vnum in refs:
        if ref_kind == "call" and "call" in tables and vnum not in tables["call"] and "$" not in str(vnum):
            report.add(ERROR, "trigger-call-missing", f"{where}: {name}: nessun trigger di questo possessore ne' programma di zona ha l'id '{vnum}'", file, line)
        elif ref_kind == "breath" and "$" not in str(vnum) and vnum not in known_breaths():
            report.add(ERROR, "breath-unknown", f"{where}: {name}: il soffio '{vnum}' non e' registrato", file, line)
        elif ref_kind in tables and vnum not in tables[ref_kind]:
            label = {"room": "la stanza", "mob": "il mob", "object": "l'oggetto", "quest": "la quest"}[ref_kind]
            report.add(ERROR, f"trigger-{ref_kind}-missing", f"{where}: {name}: {label} {vnum} non esiste", file, line)
    if name == "mpquest" and args[0].lower() == "advance" and (quest := tables["quest"].get(args[2])) is not None \
            and args[3] not in {o.id for o in quest.objectives}:
        report.add(ERROR, "trigger-command-invalid", f"{where}: mpquest: la quest {args[2]} non ha l'obiettivo '{args[3]}'", file, line)
    if name in ("mpgiveexp", "mpgivemoney") and args[1].isdecimal() and int(args[1]) > (cap := report.triggers.max_give_exp if name == "mpgiveexp" else report.triggers.max_give_money):
        report.add(WARNING, "trigger-give-capped", f"{where}: {name} {args[1]}: oltre il tetto {cap} (triggers.max_give_{name[6:]}), il gioco lo riduce", file, line)
    if name == "mppurge" and args == ["self"] and kind != "mob":
        report.add(ERROR, "trigger-command-invalid", f"{where}: mppurge self vale solo per i mob", file, line)
    inner = args[1:] if name in ("mpat", "mpforce") else args if name == "mpcommand" else []
    if inner and kind != "mob" and inner[0] not in ROOM_VERBS:
        report.add(ERROR, "trigger-command-unknown", f"{where}: {name}: oggetti e stanze possono usare solo mpecho, mpechoat, mpechoaround", file, line)
    elif inner and inner[0] not in commands and inner[0] not in ROOM_VERBS:
        report.add(ERROR, "trigger-command-unknown", f"{where}: {name}: il comando '{inner[0]}' non esiste", file, line)


def _check_triggers(report: Report, where: str, kind: str, owner: Any, file: Path, at: Any, races: Any, classes: Any, field_: str,
                    forms: dict[str, dict[Any, Any]]) -> None:
    """Tipo ammesso per chi lo possiede e azioni dei trigger (`trigger N` parte da 0, come lo legge l'editor)."""

    triggers = getattr(owner, field_)
    ids = [t.id for t in triggers if t.id]
    forms = {**forms, "call": {**forms.get("program", {}), **dict.fromkeys(ids)}}
    for n, trigger in enumerate(triggers):
        here = f"{where}, trigger {n}"
        if trigger.id and ids.count(trigger.id) > 1:
            report.add(ERROR, "trigger-id-duplicate", f"{here}: l'id '{trigger.id}' e' usato da piu' trigger dello stesso possessore", file, at(field_, n, "id"))
        if trigger.type not in OWNER_TYPES[kind]:
            report.add(ERROR, "trigger-type-not-allowed", f"{here}: il tipo '{trigger.type}' non vale per un {kind} (ammessi: {', '.join(OWNER_TYPES[kind])})", file, at(field_, n, "type"))
        _check_actions(report, here, kind, trigger.actions, file, at, (field_, n, "actions"), races, classes, forms)


_ITEM_KIND = {"POTION": "potion", "SCROLL": "scroll", "WAND": "wand", "STAFF": "staff"}
"""Il tipo di oggetto -> il nome usato in `item_types` di una skill."""


def _check_objects(report: Report, objects: dict[int, Any], skills: Any) -> None:
    """Gli incantesimi di pergamene, pozioni e bacchette esistono e, se la skill ha `item_types`, sono ammessi in quel tipo."""
    for vnum, (_zone, file, i, obj) in objects.items():
        names = [*getattr(obj, "spells", []), *([obj.spell] if getattr(obj, "spell", None) else [])]
        kind = _ITEM_KIND.get(str(getattr(obj, "object_type", "")).upper())
        for name in names:
            skill = skills.get(name) or skills.get(name.replace(" ", "_"))
            if skill is None:
                report.add(ERROR, "skill-unknown", f"oggetto {vnum}: l'incantesimo '{name}' non esiste", file, yaml_line(file, ("objects", i, "spells")))
            elif kind and skill.item_types is not None and kind not in skill.item_types:
                report.add(WARNING, "item-spell-not-allowed", f"oggetto {vnum}: l'incantesimo '{name}' non puo' stare in un oggetto {obj.object_type} "
                           f"(ammessi: {', '.join(skill.item_types) or 'nessuno'})", file, yaml_line(file, ("objects", i, "spells")))


def _check_flags(report: Report, rooms: dict[int, Any], mobs: dict[int, Any], objects: dict[int, Any], inert: bool, classes: Any = ()) -> None:
    """I flag di stanze, mob e oggetti sono nel catalogo (`tables/flags.yaml`, `content/flags.py`); con `inert` anche quelli che il gioco non legge.
    Per gli oggetti vale anche `ANTI_<ID CLASSE>` per ogni classe definita (anche dei pacchetti)."""

    class_ids = {c.lower() for c in classes}
    unused: dict[tuple[str, str, str], tuple[int, int | None]] = {}  # (file, tipo, flag) -> (quanti, riga del primo)

    def check(kind: str, label: str, file: Path, key: tuple[Any, ...], flags: list[str]) -> None:
        for j, flag in enumerate(flags):
            if kind == "object_extra" and normalize(flag).startswith("ANTI_") and normalize(flag)[5:].lower() in class_ids:
                continue
            if (info := lookup(kind, flag)) is None:
                hint = f" (intendevi {s}?)" if (s := suggest(kind, flag)) else ""
                report.add(WARNING, "flag-unknown", f"{label}: il flag '{flag}' non esiste{hint}", file, yaml_line(file, (*key, j)))
            elif inert and not info.implemented:
                count, first = unused.get((str(file), kind, info.name), (0, None))
                unused[(str(file), kind, info.name)] = (count + 1, first or yaml_line(file, (*key, j)))

    for vnum, (_zone, file, i, room) in rooms.items():
        check("room", f"stanza {vnum}", file, ("rooms", i, "flags"), room.flags)
    for vnum, (_zone, file, i, mob) in mobs.items():
        check("mob", f"mob {vnum}", file, ("mobs", i, "flags"), mob.flags)
    for vnum, (_zone, file, i, obj) in objects.items():
        check("object_extra", f"oggetto {vnum}", file, ("objects", i, "extra_flags"), obj.extra_flags)
        check("object_wear", f"oggetto {vnum}", file, ("objects", i, "wear_flags"), obj.wear_flags)
    names = {"room": "stanze", "mob": "mob", "object_extra": "oggetti", "object_wear": "oggetti"}
    for (file, kind, name), (count, first) in sorted(unused.items()):
        report.add(WARNING, "flag-inert", f"il flag {name} ({count} {names[kind]}) e' valido ma il gioco non lo legge ancora", file, first)


def _check_specs(report: Report, rooms: dict[int, Any], mobs: dict[int, Any], objects: dict[int, Any], inert: bool) -> None:
    """Il campo `spec:` di mob, oggetti e stanze: nome del catalogo o registrato (`spec-unknown`), campo che l'alias richiede
    (`spec-field-missing`) e, con `inert`, spec riservata senza comportamento (`spec-inert`, una riga per file e spec)."""
    from pachimud.spec.catalog import catalog, satisfied, status, suggest  # in funzione: rompe un ciclo di import

    unused: dict[tuple[str, str, str], tuple[int, int | None]] = {}  # (file, tipo, spec) -> (quanti, riga della prima)
    for kind, table, label, group in (("room", rooms, "stanza", "rooms"), ("mob", mobs, "mob", "mobs"), ("object", objects, "oggetto", "objects")):
        for vnum, (_zone, file, i, proto) in table.items():
            name = getattr(proto, "spec", None)
            if not name:
                continue
            line = yaml_line(file, (group, i, "spec"))
            if (state := status(kind, name)) is None:
                hint = f" (intendevi {s}?)" if (s := suggest(kind, name)) else ""
                report.add(ERROR, "spec-unknown", f"{label} {vnum}: la spec '{name}' non esiste{hint}", file, line)
            elif state == "alias" and (requires := catalog(kind)[name].requires) and not satisfied(proto, requires):
                report.add(WARNING, "spec-field-missing", f"{label} {vnum}: la spec '{name}' richiede {' o '.join(requires)}", file, line)
            elif state == "inert" and inert:
                count, first = unused.get((str(file), kind, name), (0, None))
                unused[(str(file), kind, name)] = (count + 1, first or line)
    for (file, kind, name), (count, first) in sorted(unused.items()):
        report.add(WARNING, "spec-inert", f"la spec {kind} {name} ({count}) e' un nome riservato che il gioco non esegue ancora", file, first)


def _check_values(report: Report, mobs: dict[int, Any], objects: dict[int, Any]) -> None:
    """Valori fuori scala di mob e oggetti (livello 1-70, allineamento, thac0, CA, dadi, peso, costo): avvisi, il gioco li carica comunque."""

    def dice(vnum: int, file: Path, i: int, key: str, text: str) -> None:
        match = re.match(r"^\s*(-?\d+)d(-?\d+)\+?(-?\d+)\s*$", text)
        if match and (int(match[1]) < 1 or int(match[2]) < 1 or int(match[1]) > 200 or int(match[2]) > 1000):
            report.add(WARNING, "value-range", f"mob {vnum}: {key} '{text}' fuori scala (dadi 1-200 per 1-1000 facce)", file, yaml_line(file, ("mobs", i, key)))

    for vnum, (_zone, file, i, mob) in mobs.items():
        for key, value, low, high in (
            ("level", mob.level, 1, 70), ("alignment", mob.alignment, -1000, 1000), ("thac0", mob.thac0, -20, 30),
            ("armor_class", mob.armor_class, -100, 100), ("attacks", mob.attacks, 1, 20),
        ):  # fmt: skip
            if not low <= value <= high:
                report.add(WARNING, "value-range", f"mob {vnum}: {key} {value} fuori da {low}..{high}", file, yaml_line(file, ("mobs", i, key)))
        dice(vnum, file, i, "hp_dice", mob.hp_dice)
        dice(vnum, file, i, "damage_dice", mob.damage_dice)
    for vnum, (_zone, file, i, obj) in objects.items():
        if not 0 <= obj.weight <= 9999:
            report.add(WARNING, "value-range", f"oggetto {vnum}: weight {obj.weight} fuori da 0..9999", file, yaml_line(file, ("objects", i, "weight")))
        if obj.cost < 0:  # rent -1 = non affittabile
            report.add(WARNING, "value-range", f"oggetto {vnum}: cost non puo' essere negativo", file, yaml_line(file, ("objects", i, "cost")))


def _check_shops(report: Report, mobs: dict[int, Any], resets: list[tuple[Any, Path]]) -> None:
    """Limiti dei negozi (5 merci e 5 tipi, orari 0-28), guadagno comprando e rivendendo e negoziante nella stanza del negozio."""
    placed: dict[int, set[int]] = {}
    for data, _file in resets:
        for r in data.resets.mobs:
            placed.setdefault(r.mob_vnum, set()).add(r.room_vnum)
    for vnum, (_zone, file, i, mob) in mobs.items():
        if (shop := mob.shop) is None:
            continue

        def at(*key: Any) -> int | None:
            return yaml_line(file, ("mobs", i, "shop", *key))

        where = f"mob {vnum}"
        if len(shop.produces) > 5:
            report.add(WARNING, "shop-limit", f"{where}: il negozio vende {len(shop.produces)} merci, il massimo e' 5", file, at("produces"))
        if len(shop.trades) > 5:
            report.add(WARNING, "shop-limit", f"{where}: il negozio compra {len(shop.trades)} tipi, il massimo e' 5", file, at("trades"))
        for key in ("open1", "close1", "open2", "close2"):
            if not 0 <= getattr(shop, key) <= 28:
                report.add(WARNING, "shop-hours", f"{where}: {key} {getattr(shop, key)} fuori da 0..28", file, at(key))
        if shop.close1 < shop.open1 or (shop.close2 and shop.close2 < shop.open2):
            report.add(WARNING, "shop-hours", f"{where}: un orario di chiusura precede quello di apertura", file, at("close1"))
        if shop.profit_sell > shop.profit_buy:
            report.add(WARNING, "shop-arbitrage", f"{where}: profit_sell {shop.profit_sell} > profit_buy {shop.profit_buy}: comprando e rivendendo si guadagna", file, at("profit_sell"))
        if shop.room is not None and vnum in placed and shop.room not in placed[vnum]:
            report.add(WARNING, "shop-keeper-room", f"{where}: il negoziante e' caricato nelle stanze {sorted(placed[vnum])} ma il negozio e' nella {shop.room}: non vende mai", file, at("room"))


def _check_resets(report: Report, resets: list[tuple[Any, Path]], rooms: dict[int, Any], mobs: dict[int, Any], objects: dict[int, Any]) -> None:
    """Ogni reset nomina mob, oggetti e stanze che esistono."""

    def contents(items: Any, file: Path, where: str, key: tuple[Any, ...]) -> None:
        for j, item in enumerate(items):
            if item.obj_vnum not in objects:
                report.add(ERROR, "object-missing", f"{where}: l'oggetto {item.obj_vnum} non esiste", file, yaml_line(file, (*key, j, "obj_vnum")))
            if wear := getattr(item, "wear_slot", None):
                if wear.upper() not in ObjectWearPosition.__members__:
                    report.add(ERROR, "wear-slot-invalid", f"{where}: wear_slot '{wear}' sconosciuto", file, yaml_line(file, (*key, j, "wear_slot")))
            contents(item.contains, file, where, (*key, j, "contains"))

    for data, file in resets:
        for i, r in enumerate(data.resets.mobs):
            if r.mob_vnum not in mobs:
                report.add(ERROR, "mob-missing", f"reset: il mob {r.mob_vnum} non esiste", file, yaml_line(file, ("resets", "mobs", i, "mob_vnum")))
            if r.room_vnum not in rooms:
                report.add(ERROR, "room-missing", f"reset del mob {r.mob_vnum}: la stanza {r.room_vnum} non esiste", file, yaml_line(file, ("resets", "mobs", i, "room_vnum")))
            contents(r.inventory, file, f"reset del mob {r.mob_vnum}", ("resets", "mobs", i, "inventory"))
        for i, r in enumerate(data.resets.objects):
            if r.obj_vnum not in objects:
                report.add(ERROR, "object-missing", f"reset: l'oggetto {r.obj_vnum} non esiste", file, yaml_line(file, ("resets", "objects", i, "obj_vnum")))
            if r.room_vnum not in rooms:
                report.add(ERROR, "room-missing", f"reset dell'oggetto {r.obj_vnum}: la stanza {r.room_vnum} non esiste", file, yaml_line(file, ("resets", "objects", i, "room_vnum")))
            contents(r.contains, file, f"reset dell'oggetto {r.obj_vnum}", ("resets", "objects", i, "contains"))
        for i, r in enumerate(data.resets.doors):
            if r.room_vnum not in rooms:
                report.add(ERROR, "room-missing", f"reset di porta: la stanza {r.room_vnum} non esiste", file, yaml_line(file, ("resets", "doors", i, "room_vnum")))
            elif r.direction.upper() not in rooms[r.room_vnum][3].exits:
                report.add(WARNING, "door-exit-missing", f"reset di porta: la stanza {r.room_vnum} non ha l'uscita {r.direction.lower()}", file, yaml_line(file, ("resets", "doors", i)))


# --- vnum richiesti dal codice e dalle skill ----------------------------------------------------------------------------


def _check_required(report: Report, roots: list[Path], skills: dict[str, Any]) -> None:
    """I mob e gli oggetti che il codice e le skill evocano o cercano devono esistere (una zona di serie li definisce)."""
    index = report.index
    stones = {stone for _, stone in ELEMENTALS.values()}
    try:
        from pachimud.command.explore_skills import FOUND_FOOD, FOUND_WATER  # in funzione: rompe un ciclo di import

        stones |= {FOUND_FOOD, FOUND_WATER}
    except ImportError:
        pass
    for vnum in sorted(stones - index.objects.keys()):
        report.add(ERROR, "required-vnum-missing", f"l'oggetto {vnum} (usato dal codice: pietre degli elementali, cibo e acqua trovati) non esiste")
    for vnum in sorted(({m for m, _ in ELEMENTALS.values()} | {GOLEM_VNUM, ZOMBIE_VNUM}) - index.mobs.keys()):
        report.add(ERROR, "required-vnum-missing", f"il mob {vnum} (usato dal codice: elementali, golem, zombie) non esiste")
    ranges: set[int] = set()
    for sid, skill in skills.items():
        for effect in skill.effects:
            if effect.get("type") != "summon":
                continue
            for vnum in [*(effect.get("mobs") or []), *(v for _, v in effect.get("by_level") or [])]:
                if vnum not in index.mobs:
                    report.add(ERROR, "summon-vnum-missing", f"skill '{sid}': evoca il mob {vnum}, che non esiste")
            if "mob_range" in effect:
                first, last = effect["mob_range"]
                ranges.update(v for v in range(first, last + 1) if v not in index.mobs)
    for vnum in sorted(ranges):
        report.add(WARNING, "summon-range-missing", f"un intervallo di evocazione include il vnum {vnum}, che non esiste (l'evocazione lo salta)")
    for root in roots:
        for form in _forms(root):
            if isinstance(form.get("vnum"), int) and form["vnum"] not in index.mobs:
                report.add(WARNING, "polymorph-form-missing", f"polymorph: la forma '{form.get('name')}' usa il mob {form['vnum']}, che non esiste", root / "tables" / "polymorph.yaml")


# --- testi lunghi --------------------------------------------------------------------------------------------------------


def _check_texts(report: Report, roots: list[Path]) -> None:
    """I testi `texts/<nome>.<lingua>.txt` esistono in ogni lingua che ne ha almeno uno."""
    langs: dict[str, set[str]] = {}
    for root in roots:
        for path in (root / "texts").glob("*.txt") if (root / "texts").is_dir() else []:
            name, _, lang = path.stem.rpartition(".")
            langs.setdefault(name, set()).add(lang)
    every = set().union(*langs.values()) if langs else set()
    for name, have in sorted(langs.items()):
        for lang in sorted(every - have):
            report.add(WARNING, "text-missing-language", f"il testo '{name}' non c'e' in {lang}", f"texts/{name}.{lang}.txt")
