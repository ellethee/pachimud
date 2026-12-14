"""Comandi CLI per i cataloghi di traduzione (`pachimud locale ...`)."""

import logging
import re
from pathlib import Path

import typer

from ..config.loader import load_pachimud_config
from ..config.paths import PACKAGED_DEFINITIONS
from .translator import Translator
from pachimud.server.colors import is_color_tag
from ..command import discover_commands
from ..command.definitions import declared_keys
from ..command.registry import COMMANDS
from ..social.actions import register_socials
from ..social.loader import load_socials
from .helpers.catalog_tools import keys_in_code
from .helpers.catalog_tools import flat_keys, keys_in_code, load_lang
from .helpers.catalog_tools import format_file, yaml_files
from .helpers.catalog_tools import flat_keys, load_lang, remove_key, save
from .helpers.catalog_tools import TODO, add_key, flat_keys, load_lang, save

app = typer.Typer(no_args_is_help=True, help="Strumenti per i cataloghi di traduzione.")

_USED = (
    re.compile(r'\bt\(\s*"([a-z_]+\.[a-z_.]+)"'),
    re.compile(r'"((?:tick|login|character)\.[a-z_]+)"'),
    # chiavi passate a qrm/echo/message: qualunque stringa intera che inizia con un prefisso dei cataloghi
    re.compile(r'"((?:commands|errors|common|groups)\.[a-z_.]+[a-z_])"'),
)
# Ogni comando deve avere `commands.<gruppo>.<comando>.help.usage` e `.help.description`.
_REQUIRED_HELP = ("usage", "description")
_TODO = "TODO"
# chiavi costruite con `f"{kind}.{id}.name"` (nessuna parte fissa da riconoscere): una per ogni razza/classe definita
_DATA_DRIVEN = ("race.", "class.")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _load(cfg_path: str) -> tuple[Translator, Path]:
    """Carica i cataloghi indicati dalla configurazione; ritorna anche la cartella dei sorgenti."""
    cfg = load_pachimud_config(cfg_path)
    return Translator.load([r / "locales" for r in cfg.definition_roots], cfg.default_language), Path(__file__).parent.parent


def _placeholders(text: str) -> set[str]:
    """Nomi dei segnaposto di `text` (le graffe raddoppiate sono letterali); le desinenze di genere (`sexend`,
    `target_sexend`...) non contano: una lingua puo' non averne bisogno."""
    names = _PLACEHOLDER.findall(text.replace("{{", "").replace("}}", ""))

    return {n for n in names if not n.endswith("sexend") and not is_color_tag(n)}


def _keys_used_in_code(src: Path) -> set[str]:
    """Chiavi citate come stringa letterale nel codice (le chiavi composte dinamicamente non si vedono)."""
    used: set[str] = set()
    for path in src.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for rx in _USED:
            used |= set(rx.findall(text))
    return used


@app.command()
def check(
    cfg_path: str = "pachimud.yaml",
    unused: bool = typer.Option(False, "--unused", help="Elenca anche le chiavi mai citate nel codice (euristico: contano i letterali e i prefissi `f\"a.b.{x}\"`)."),
) -> None:
    """Confronta le lingue con quella predefinita; esce con 1 se trova errori."""
    tr, src = _load(cfg_path)
    base = tr.catalogs.get(tr.default, {})
    errors = 0
    for lang in tr.languages:
        if lang == tr.default:
            continue
        cat = tr.catalogs[lang]
        for key in sorted(base.keys() - cat.keys()):
            typer.echo(f"[{lang}] manca: {key}")
            errors += 1
        for key in sorted(cat.keys() - base.keys()):
            typer.echo(f"[{lang}] in piu': {key}")
            errors += 1
        for key in sorted(base.keys() & cat.keys()):
            if _placeholders(base[key]) != _placeholders(cat[key]):
                typer.echo(f"[{lang}] segnaposto diversi: {key}")
                errors += 1

    logging.getLogger("pachimud.command.registry").setLevel(logging.WARNING)  # niente log di registrazione nell'output
    discover_commands()

    register_socials(load_socials(list(load_pachimud_config(cfg_path).definition_roots)))  # anche i social hanno bisogno dell'help
    for cmd in sorted(set(COMMANDS.values()), key=lambda c: (c.group, c.name)):
        for lang in tr.languages:
            for name in _REQUIRED_HELP:
                key = f"commands.{cmd.group}.{cmd.name}.help.{name}"
                if key not in tr.catalogs[lang] and f"commands.{cmd.group}.help.{name}" not in tr.catalogs[lang]:  # o l'help del gruppo
                    typer.echo(f"[{lang}] comando senza help: {key}")
                    errors += 1
    for key in sorted(_keys_used_in_code(src) - base.keys()):
        typer.echo(f"[{tr.default}] usata nel codice ma non definita: {key}")
        errors += 1
    for lang in tr.languages:
        for key in sorted(k for k, v in tr.catalogs[lang].items() if v == _TODO):
            typer.echo(f"[{lang}] da tradurre (TODO): {key}")
    if unused:

        literal, prefixes = keys_in_code(src, {k.split(".")[0] for k in base})
        literal |= _keys_used_in_code(src) | declared_keys(load_pachimud_config(cfg_path).definition_roots)  # i comandi dichiarati in YAML
        sources = "\n".join(p.read_text(encoding="utf-8") for p in src.rglob("*.py"))
        for key in sorted(base.keys() - literal):
            if "." not in key and (f'"{key}"' in sources or f"'{key}'" in sources):
                continue  # chiave di un solo livello (`someone`): basta che compaia tra apici
            if key.endswith((".help.usage", ".help.description")) or any(key.startswith(p) for p in prefixes):
                continue  # help dei comandi (letto dal registro) e chiavi composte a runtime (`f"a.b.{x}"`)
            typer.echo(f"non citata nel codice: {key}")
    typer.echo(f"{len(tr.languages)} lingue ({', '.join(tr.languages)}), {len(base)} chiavi, {errors} errori.")
    raise typer.Exit(1 if errors else 0)


@app.command()
def show(key: str, cfg_path: str = "pachimud.yaml") -> None:
    """Mostra il testo di una chiave in tutte le lingue."""
    tr, _ = _load(cfg_path)
    for lang in tr.languages:
        typer.echo(f"{lang}: {tr.catalogs[lang].get(key, '<manca>')}")


@app.command()
def find(text: str, cfg_path: str = "pachimud.yaml") -> None:
    """Cerca `text` (senza maiuscole) nelle chiavi e nei testi di ogni lingua."""
    tr, _ = _load(cfg_path)
    needle = text.lower()
    for lang in tr.languages:
        for key, value in sorted(tr.catalogs[lang].items()):
            if needle in key.lower() or needle in value.lower():
                typer.echo(f"[{lang}] {key}: {value}")


@app.command()
def new(
    name: str = typer.Argument(..., help="Percorso relativo alla lingua, senza estensione (es. `movement/others`)."),
    locales: Path = typer.Option(PACKAGED_DEFINITIONS / "locales", help="Cartella `locales` dove creare i file."),
) -> None:
    """Crea un file YAML vuoto con lo stesso percorso in ogni lingua; la cartella ne e' il prefisso delle chiavi."""
    root = locales
    rel = Path(name.removesuffix(".yaml") + ".yaml")
    if rel.is_absolute() or ".." in rel.parts:
        raise typer.BadParameter("il percorso deve essere relativo alla cartella della lingua")
    langs = sorted(p for p in root.iterdir() if p.is_dir())
    if exists := [p for p in (d / rel for d in langs) if p.exists()]:
        raise typer.BadParameter(f"esiste gia': {', '.join(map(str, exists))}")
    prefix = ".".join(rel.parent.parts)
    header = f"# Chiavi con prefisso '{prefix}.'\n" if prefix else "# Chiavi senza prefisso\n"
    for lang_dir in langs:
        path = lang_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(header, encoding="utf-8")
        typer.echo(path)


def _locales_dir(path: Path | None, cfg_path: str) -> tuple[Path, str]:
    """Cartella dei cataloghi (`path`, `path/locales` o quella della configurazione) e lingua predefinita."""
    cfg = load_pachimud_config(cfg_path)
    root = path or PACKAGED_DEFINITIONS
    return (root / "locales" if (root / "locales").is_dir() else root), cfg.default_language


def _code_keys(locales: Path, default: str) -> tuple[set[str], set[str]]:
    """Chiavi usate dal codice: letterali, prefissi dinamici e `help.usage/description` dei comandi registrati."""

    default_dir = locales / default
    roots = {k.split(".")[0] for k in flat_keys(default_dir, load_lang(default_dir))}
    keys, prefixes = keys_in_code(Path(__file__).parent.parent, roots)
    keys |= declared_keys([locales.parent, PACKAGED_DEFINITIONS])  # i comandi dichiarati in YAML citano chiavi che il codice non nomina
    logging.getLogger("pachimud.command.registry").setLevel(logging.WARNING)
    discover_commands()
    for cmd in COMMANDS.values():
        keys |= {f"commands.{cmd.group}.{cmd.name}.help.{name}" for name in _REQUIRED_HELP}
    return keys, prefixes


@app.command("format")
def format_cmd(
    path: Path | None = typer.Argument(None, help="Cartella o file YAML (default: i testi del pacchetto)."),
    cfg_path: str = "pachimud.yaml",
    check_only: bool = typer.Option(False, "--check", help="Non scrive: elenca i file da riformattare, esce con 1."),
) -> None:
    """Riformatta i file YAML (commenti e testi restano com'erano)."""

    root = path or PACKAGED_DEFINITIONS
    changed = [p for p in yaml_files(root) if format_file(p, write=not check_only)]
    for p in changed:
        typer.echo(f"{'da riformattare' if check_only else 'riformattato'}: {p}")
    typer.echo(f"{len(changed)} file {'da riformattare' if check_only else 'riformattati'}.")
    raise typer.Exit(1 if changed and check_only else 0)


@app.command()
def clean(
    path: Path | None = typer.Argument(None, help="Cartella `definitions` o `locales` (default: i testi del pacchetto)."),
    cfg_path: str = "pachimud.yaml",
    apply: bool = typer.Option(False, "--apply", help="Cancella davvero (senza, elenca soltanto)."),
    keep: list[str] = typer.Option([], "--keep", help="Prefisso di chiavi da non toccare (ripetibile)."),
) -> None:
    """Elimina le chiavi mai citate nel codice (euristico: le chiavi composte a runtime si riconoscono dal prefisso)."""

    locales, default = _locales_dir(path, cfg_path)
    keys, prefixes = _code_keys(locales, default)
    prefixes |= {*_DATA_DRIVEN, *keep}
    total = 0
    for lang_dir in sorted(p for p in locales.iterdir() if p.is_dir()):
        docs = load_lang(lang_dir)
        for key, file in sorted(flat_keys(lang_dir, docs).items()):
            if key in keys or key.startswith(tuple(prefixes)):
                continue
            typer.echo(f"[{lang_dir.name}] {'rimossa' if apply else 'inutilizzata'}: {key}")
            total += 1
            if apply:
                remove_key(lang_dir, docs, key, file)
        if apply:
            save(docs)
    typer.echo(f"{total} chiavi {'rimosse' if apply else 'inutilizzate (usa --apply per rimuoverle)'}.")


@app.command()
def equalize(
    path: Path | None = typer.Argument(None, help="Cartella `definitions` o `locales` (default: i testi del pacchetto)."),
    cfg_path: str = "pachimud.yaml",
    dry_run: bool = typer.Option(False, "--dry-run", help="Elenca le chiavi da creare senza scrivere."),
) -> None:
    """Crea (con valore `TODO`) le chiavi usate dal codice o presenti in un'altra lingua e mancanti in una lingua.

    Il file e' quello che gia' contiene il gruppo della chiave, altrimenti uno nuovo come `commands/<gruppo>.yaml`."""

    locales, default = _locales_dir(path, cfg_path)
    langs = sorted(p for p in locales.iterdir() if p.is_dir())
    keys, _ = _code_keys(locales, default)
    wanted = keys.union(*(flat_keys(d, load_lang(d)) for d in langs))
    total = 0
    for lang_dir in langs:
        docs = load_lang(lang_dir)
        for key in sorted(wanted - set(flat_keys(lang_dir, docs))):
            if file := add_key(lang_dir, docs, key, TODO):
                typer.echo(f"[{lang_dir.name}] {file.relative_to(locales)}: {key}")
                total += 1
            else:
                typer.echo(f"[{lang_dir.name}] conflitto, saltata: {key}")
        if not dry_run:
            save(docs, delete_empty=False)
    typer.echo(f"{total} chiavi {'da creare' if dry_run else 'create'}.")
