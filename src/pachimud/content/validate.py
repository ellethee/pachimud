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
`affect-unknown` (`content/worldcheck.py`), `flag-alias-duplicate`, `flag-implies-unknown`, `spec-requires-unknown`, `equipment-flag-unknown`, `equipment-slot-missing`, `table-duplicate`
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
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

from pachimud.config import tables
from pachimud.config.balance import balance
from pachimud.config import gmcp as _gmcp  # noqa: F401  # registra il catalogo gmcp (lo legge il server, `validate` lo controlla)
from pachimud.config.layers import load_layered
from pachimud.config.loader import YamlLoader
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.config.schema.pachimud import PachimudConfig, TriggersConfig

from . import commandcheck, questcheck, stablecheck, style, summary, tablecheck, transportcheck, zonecheck  # noqa: F401  # l'ordine di import e' pinnato dallo snapshot dei registri
from .options import ValidateOptions
from .report import ERROR, WARNING, Report, _exception_issue, _schema_issues, yaml_line
from pachimud.config.loader import read_raw_config, rebase_paths
from pachimud.i18n.helpers.catalog_tools import diff_catalogs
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
from pachimud.common.registry import resolve_ref
from pachimud.skill.handlers import _OBJECT_HANDLERS, resolve_handler
from pachimud.skill.expr import evaluate, variables
from pachimud.skill import conjuring, object_spells  # noqa: F401  # registrano gli handler: l'ordine di import e' pinnato dallo snapshot dei registri
from pachimud.command import discover_commands
# Gli import seguenti servono solo per l'ordine di registrazione (pinnato da tests/data/registries_*.json.gz): usati da triggercheck.
from pachimud.command.registry import COMMANDS  # noqa: F401
from pachimud.trigger.engine import CMP  # noqa: F401
from pachimud.trigger.registry import ACTIONS, CONDITIONS  # noqa: F401
from pachimud.trigger.schema import MOB_ONLY_MP, MP_VERBS, ROOM_VERBS, VAR_REF, VARIABLES, Condition, IfBlock  # noqa: F401
from pachimud.character.race.enums import AffectedByFlags  # noqa: F401
from pachimud.trigger import mpcommands  # noqa: F401
from pachimud.trigger.schema import OWNER_TYPES  # noqa: F401
from pachimud.trigger import functions as fn  # noqa: F401

from . import triggercheck, worldcheck  # noqa: F401
from pachimud.character.classes.overlay import apply_race_overlay, apply_skill_overlay, load_class_overlays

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
        raw = rebase_paths(read_raw_config(cfg_path), Path(cfg_path).resolve().parent)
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
    table_roots = roots
    if extensions is not None:
        try:
            from pachimud.extensions import definitions_paths, load_extensions  # in funzione: serve solo a chi carica le estensioni

            load_extensions(extensions)
            seen = {r.resolve() for r in roots}  # i cataloghi delle estensioni (le spec senza codice), subito dopo quelli di serie come nel server
            table_roots = [*roots[:1], *(p for p in definitions_paths(extensions) if p.resolve() not in seen), *roots[1:]]
        except Exception as exc:  # noqa: BLE001 - diventa un problema del rapporto
            report.add(ERROR, "extension-load", f"{type(exc).__name__}: {exc}")
    with tables.trial(table_roots, on_error=lambda _exc: None):  # i cataloghi di tables/ degli strati validati (gli errori li da' tablecheck)
        catalogs = _check_locales(report, roots, default_language)
        _check_tables(report, roots)
        races, classes, skills = _check_definitions(report, roots, catalogs)
        tablecheck.check_tables(report, roots, {"languages": sorted(catalogs), "catalogs": catalogs, "races": races, "classes": classes, "skills": skills})
        forms = [f for root in roots for f in _forms(root)]
        zones = worldcheck.check_zones(report, roots, races, classes, skills, forms, inert, start_room, options or ValidateOptions())
        astral = balance.zone.astral_entrance
        if astral is not None and astral not in report.index.rooms and not worldcheck.in_prototype_zone(zones, astral):
            report.add(ERROR, "table-invalid", f"balance.zone.astral_entrance: nessuna stanza con vnum {astral}")
        _check_required(report, roots, skills)
        _check_texts(report, roots)
        commandcheck.check_commands(report, roots, catalogs, set(_social_names(roots)))
    if start_room is not None and start_room not in report.index.rooms and not worldcheck.in_prototype_zone(zones, start_room):
        report.add(ERROR, "start-room-missing", f"start_room {start_room}: nessuna stanza con questo vnum")
    return report


def _social_names(roots: list[Path]) -> list[str]:
    """I nomi dei social (che si registrano come comandi all'avvio) di tutti gli strati; vuoto se non si leggono (l'errore lo da' `_check_tables`)."""
    try:
        return [n for name, s in load_socials(roots).items() for n in (name, *s.aliases)]
    except Exception:  # noqa: BLE001 - l'errore lo da' `_check_tables`
        return []


# --- cataloghi di traduzione -----------------------------------------------------------------------------------------


def _check_locales(report: Report, roots: list[Path], default: str) -> dict[str, dict[str, str]]:
    """Carica i cataloghi e confronta le lingue (chiavi mancanti o in piu', segnaposto diversi, come `locale check`)."""

    try:
        tr = Translator.load([root / "locales" for root in roots], default)
    except Exception as exc:  # noqa: BLE001 - diventa un problema del rapporto
        report.add(ERROR, "locale-load", f"{type(exc).__name__}: {exc}")
        return {}
    for kind, lang, key in diff_catalogs(tr.catalogs, tr.default):
        text = {"missing": f"manca la chiave {key}", "extra": f"chiave in piu': {key}", "placeholder": f"segnaposto diversi: {key}"}[kind]
        report.add(ERROR, {"missing": "locale-missing", "extra": "locale-extra", "placeholder": "locale-placeholder"}[kind], f"[{lang}] {text}", f"locales/{lang}")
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
            except Exception as exc:  # noqa: BLE001 - diventa un problema del rapporto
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
    for attr in ("races", "race_choices"):
        for rid in getattr(cls, attr):
            if rid != "*" and rid not in races:
                report.add(WARNING, "race-not-defined", f"classe '{cid}': {attr} nomina la razza '{rid}', che non e' definita", file, yaml_line(file, (attr, rid)))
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


def _enabled(items: dict[str, Any]) -> dict[str, Any]:
    """Le definizioni che non hanno `disabled: true`."""
    return {k: v for k, v in items.items() if not v.disabled}


def _check_definitions(report: Report, roots: list[Path], catalogs: dict[str, dict[str, str]]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Razze, classi e skill a strati: schema, riferimenti fra loro, handler ed effetti, traduzioni dei testi."""
    languages = sorted(catalogs)


    overlays = load_class_overlays(roots)
    all_races, race_files = _layered(report, roots, "races", "race_id", LoaderRace, overlay=lambda k, d: apply_race_overlay(k, d, overlays))
    races = _enabled(all_races)
    all_classes, class_files = _layered(report, roots, "classes", "class_id", LoaderClass)
    all_skills, skill_files = _layered(report, roots, "skills", "skill_id", LoaderSkill, skip_dotted=True, overlay=lambda k, d: apply_skill_overlay(k, d, overlays))
    classes, skills = _enabled(all_classes), _enabled(all_skills)
    report.index.races, report.index.classes, report.index.skills = set(races), set(classes), set(skills)
    report.index.abbreviations = {c.abbreviation.lower() for c in classes.values() if c.abbreviation}
    report.index.class_indexes = {c.index for c in classes.values() if c.index is not None}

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
    if skill.object_handler and resolve_ref(_OBJECT_HANDLERS, skill.object_handler) is None:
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
    formulas = _action_formulas(report, sid, skill, file)
    _check_action_formulas(report, sid, formulas, file, classes)
    _check_action_says(report, sid, skill.action, file, skills, catalogs)


def _action_formulas(report: Report, sid: str, skill: Any, file: Path) -> list[tuple[tuple[Any, ...], str | int]]:
    """Le formule di un `action:` con il loro percorso nel YAML; segnala intanto i passi `message` senza testi."""
    action = skill.action
    formulas: list[tuple[tuple[Any, ...], str | int]] = [(("roll",), action.roll), *((("checks", i, "if"), c.if_) for i, c in enumerate(action.checks))]
    for branch in ("before", "success", "failure"):
        for i, step in enumerate(getattr(action, branch)):
            formulas += [((branch, i, name), value) for name in ("if", "amount", "pulses", "duration")
                         if (value := getattr(step, "if_" if name == "if" else name)) is not None]
            if step.type == "message" and all(skill.message(f"{part}.{step.key}") is None for part in ("player", "target", "room")):
                report.add(ERROR, "action-message-missing", f"skill '{sid}': il passo message '{step.key}' non ha testi (player.{step.key}, target.{step.key} o room.{step.key} in messages:)", file, yaml_line(file, ("action", branch, i)))
    return formulas


def _check_action_formulas(report: Report, sid: str, formulas: list[tuple[tuple[Any, ...], str | int]], file: Path, classes: set[str]) -> None:
    """`action-invalid`: la formula si legge e usa solo fatti dell'azione o classi."""
    from pachimud.skill.actions import is_fact  # in funzione: importa i moduli dei comandi, gia' scoperti da `_validate`

    for loc, formula in formulas:
        try:
            unknown = {n for n in variables(formula) if not is_fact(n)} - classes
        except (ValueError, SyntaxError) as exc:
            report.add(ERROR, "action-invalid", f"skill '{sid}': la formula '{formula}' non e' valida ({exc})", file, yaml_line(file, ("action", *loc)))
            continue
        if unknown:
            report.add(ERROR, "action-invalid", f"skill '{sid}': la formula '{formula}' usa {', '.join(sorted(unknown))}: non sono fatti dell'azione ne' classi", file, yaml_line(file, ("action", *loc)))


def _check_action_says(report: Report, sid: str, action: Any, file: Path, skills: dict[str, Any], catalogs: dict[str, dict[str, str]]) -> None:
    """`action-message-missing`: i `say` dei controlli e i testi `no_target`/`self_target` esistono (nei cataloghi o nella skill indicata)."""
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


# --- vnum richiesti dal codice e dalle skill ----------------------------------------------------------------------------


def _check_required(report: Report, roots: list[Path], skills: dict[str, Any]) -> None:
    """I mob e gli oggetti che il codice e le skill evocano o cercano devono esistere (una zona di serie li definisce)."""
    _check_summon_vnums(report, skills)
    for root in roots:
        for form in _forms(root):
            if isinstance(form.get("vnum"), int) and form["vnum"] not in report.index.mobs:
                report.add(WARNING, "polymorph-form-missing", f"polymorph: la forma '{form.get('name')}' usa il mob {form['vnum']}, che non esiste", root / "tables" / "polymorph.yaml")


def _check_summon_vnums(report: Report, skills: dict[str, Any]) -> None:
    """I mob che gli effetti `summon` delle skill evocano esistono (un vnum mancante dentro `mob_range` e' solo un avviso)."""
    index = report.index
    ranges: set[int] = set()
    for sid, skill in skills.items():
        if skill.creates is not None and skill.creates not in index.objects:
            report.add(ERROR, "required-vnum-missing", f"skill '{sid}': l'oggetto {skill.creates} di `creates` non esiste")
        for conjure in skill.conjures.values():
            if conjure.mob not in index.mobs:
                report.add(ERROR, "summon-vnum-missing", f"skill '{sid}': evoca il mob {conjure.mob}, che non esiste")
            if conjure.item is not None and conjure.item not in index.objects:
                report.add(ERROR, "required-vnum-missing", f"skill '{sid}': l'oggetto {conjure.item} da sacrificare non esiste")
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
