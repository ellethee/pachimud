import asyncio
import gc
import inspect
from collections.abc import Callable
import logging
import logging.config
import os
import signal
import threading
from importlib.metadata import version as get_version
from logging import getLogger
from pathlib import Path

import telnetlib3
import typer

from .config.json_schema import DEFAULT_OUT_DIR, export_json_schemas
from .command.registry import COMMANDS
from .config.logging import LOGGING_CONFIG, apply_logging_config
from .i18n.cli import app as locale_app
from .server.livectl import LivectlServer
from .server.protocols import TelnetServerMccp2, proxied_server
from .server.instance import get_server
from .server.tick import Ticker
from .server.metrics import METRICS_INTERVAL
from .weather.events import emit_async
from .config.loader import ConfigError, load_pachimud_config, read_raw_config
from .config.schema.pachimud import PachimudConfig
from .database import migrate
from .database import transfer
import json
from .content import roots_from_config, validate_content
from .content.summary import format_summary
from .content.scaffold import ScaffoldError, apply_plan, plan_new

logging.config.dictConfig(LOGGING_CONFIG)
logger = getLogger(__name__)

app = typer.Typer(no_args_is_help=True)
app.add_typer(locale_app, name="locale")


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(get_version("pachimud"))
        raise typer.Exit()


@app.callback()
def pachimud(
    version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Mostra la versione ed esce.",
    ),
) -> None:
    """Gestisce i comandi PachIMUD."""


FORCED_EXIT_GRACE = 5.0
"""Secondi concessi, dopo `performance.shutdown_timeout`, a chiusura del canale live e del database prima dell'uscita forzata."""

REBOOT_EXIT_CODE = 75
"""Codice d'uscita di `shutdown reboot` andato a buon fine (`EX_TEMPFAIL`): Docker (`restart: on-failure`) e systemd
(`RestartForceExitStatus=75`) rilanciano il gioco; `shutdown` esce con 0 e resta spento, 1 se qualcosa non e' stato salvato."""


def _force_exit() -> None:
    """L'arresto e' bloccato oltre il tempo massimo (un database che non risponde): esce subito con codice 1."""
    logger.critical("Arresto bloccato oltre il tempo massimo: uscita forzata.")
    os._exit(1)


async def run_server(cfg_path: str) -> int:
    """Avvia il server MUD usando la configurazione indicata, fino a SIGTERM/SIGINT o al comando `shutdown`; ritorna il codice
    d'uscita: 0 (tutto salvato), `REBOOT_EXIT_CODE` (`shutdown reboot`, tutto salvato), 1 (qualcosa non e' stato salvato)."""
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):  # `kill`, systemd, `docker stop` e Ctrl-C: arresto ordinato, anche se arrivano durante
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)  # l'avvio; un secondo segnale non interrompe l'arresto
    pymud_server = get_server(cfg_path)
    pymud_server.stop_event = stop  # lo accende anche il comando `shutdown`
    apply_logging_config(pymud_server.cfg.logging)
    from .doctor import schema_problem  # in funzione: importa contenuti e database, inutili agli altri comandi

    if problem := await schema_problem(pymud_server.cfg.database_url):
        await pymud_server.engine.dispose()
        raise ConfigError(problem)  # una riga e l'uscita 1 (`cli()`), non un traceback di errori SQL
    logger.info("Comandi registrati: %d", len(set(COMMANDS.values())))  # le righe di ogni comando sono DEBUG
    # Fallisce subito all'avvio se la zona di start_room non esiste, invece di scoprirlo
    # solo al primo login (ZoneManager la ricaricherebbe comunque in shell_callback).
    await pymud_server.room_store.load()  # prima delle zone: le stanze `SAVE_ROOM` ritrovano i loro oggetti
    await emit_async("startup", pymud_server)  # estensioni: lavori una tantum all'avvio (anche asincroni: un errore e' loggato e non ferma l'avvio)
    if pymud_server.zone_manager.load_zone_by_room(pymud_server.cfg.start_room) is None:
        await pymud_server.engine.dispose()
        raise ConfigError(f"la zona della stanza iniziale {pymud_server.cfg.start_room} non si e' caricata: vedi il log sopra. Se non hai ancora un mondo, `pachimud new world` ne crea uno di tre stanze.")
    if pymud_server.cfg.performance.gc_freeze:
        gc.collect()  # prima dei clienti: la raccolta grande si paga ora, non a metà di una partita
        gc.freeze()  # definizioni e mondo iniziale non si scandiscono piu' a ogni raccolta (docs/prestazioni.md)
        logger.info("Garbage collector: %d oggetti congelati (performance.gc_freeze).", gc.get_freeze_count())
    logger.info(
        f"Starting {pymud_server.cfg.server_name} server on {pymud_server.cfg.host}:{pymud_server.cfg.port}"
    )
    server = await telnetlib3.create_server(
        host=pymud_server.cfg.host,
        port=pymud_server.cfg.port,
        shell=pymud_server.shell_callback,  # type: ignore[arg-type]
        # i client che non negoziano BINARY ricadrebbero su ASCII e una "è" ucciderebbe la shell
        force_binary=True,
        encoding_errors="replace",
        timeout=pymud_server.cfg.idle_timeout,
        compression=pymud_server.cfg.protocols.mccp,  # MCCP2: lo offre a chi lo chiede (mai dentro TLS)
        protocol_factory=proxied_server(pymud_server.cfg.protocols.proxy_protocol_from) if pymud_server.cfg.protocols.proxy_protocol_from else TelnetServerMccp2,  # non MCCP3: rompe il client di telnetlib3 (`server/protocols.py`)
    )
    pymud_server.ticker = ticker_obj = Ticker(pymud_server)
    if (metrics_every := int(pymud_server.cfg.logging.get("metrics_interval", METRICS_INTERVAL))) > 0:
        ticker_obj.on_pulse(max(1, metrics_every * 1000 // pymud_server.cfg.pulse_ms), ticker_obj.log_metrics)
    ticker = asyncio.create_task(ticker_obj.run())
    livectl = None
    if pymud_server.cfg.livectl.enabled:
        livectl = LivectlServer(pymud_server, lambda: ticker_obj.pulse)
        await livectl.start()
    await stop.wait()
    logger.info("Arresto richiesto: salvo e chiudo.")
    if limit := pymud_server.cfg.performance.shutdown_timeout:  # rete di sicurezza: se anche la pulizia finale si blocca, si esce lo stesso
        watchdog = threading.Timer(limit + FORCED_EXIT_GRACE, _force_exit)
        watchdog.daemon = True
        watchdog.start()
    try:
        saved = await pymud_server.shutdown(server, ticker)
    finally:
        if livectl:
            await livectl.stop()
        await pymud_server.engine.dispose()
        gc.unfreeze()  # il processo finisce qui; nei test (server in-process) il garbage collector torna a vedere tutto
    if metrics_every > 0:
        await ticker_obj.log_metrics()  # dopo i salvataggi dell'arresto: i contatori finiscono col processo, l'ultima riga resta nel log
    return 1 if not saved else REBOOT_EXIT_CODE if pymud_server.reboot else 0


@app.command()
def serve(cfg_path: str = "pachimud.yaml") -> None:
    """Avvia il server MUD. All'arresto (SIGTERM/SIGINT o `shutdown`) esce con 0 se ha salvato tutto, con 1 se qualcosa non e' stato
    salvato; dopo `shutdown reboot` con 75 (`REBOOT_EXIT_CODE`), che Docker e systemd usano per rilanciarlo."""
    if code := asyncio.run(run_server(cfg_path)):
        raise typer.Exit(code)


def _run_db(action: Callable[[str], None], cfg_path: str) -> None:
    """Esegue `action(database_url)` e riduce un errore di database a una riga (senza password), con exit code 1."""

    try:
        from pachimud.extensions import load_extensions  # in funzione: serve solo a chi carica le estensioni

        load_extensions(roots_from_config(cfg_path)[1]["extensions"])  # le tabelle `ext_*` delle estensioni di terzi nascono col loro import
        action(load_pachimud_config(cfg_path).database_url)
    except ConfigError:
        raise  # lo stampa `cli()`: una riga, senza il nome del tipo
    except Exception as exc:  # noqa: BLE001 - un errore di database si riduce a una riga, senza password
        reason = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
        typer.echo(f"Errore: {type(exc).__name__}: {reason}", err=True)
        if "password" in reason.lower():
            typer.echo("Suggerimento: PGPASSWORD nell'ambiente, ~/.pgpass o ${VARIABILE} nell'URL di database_url.", err=True)
        raise typer.Exit(1) from None


db_app = typer.Typer(help="Database: creazione e aggiornamento.")
app.add_typer(db_app, name="db")


@db_app.command("init")
def db_init(cfg_path: str = "pachimud.yaml") -> None:
    """Crea le tabelle in un database vuoto (`database_url` di pachimud.yaml) e lo segna aggiornato."""

    _run_db(lambda url: migrate.init(url), cfg_path)
    typer.echo("Database creato.")


@db_app.command("upgrade")
def db_upgrade(cfg_path: str = "pachimud.yaml") -> None:
    """Aggiorna il database (`database_url` di pachimud.yaml) all'ultima versione."""

    _run_db(lambda url: migrate.upgrade(url), cfg_path)


@db_app.command("copy")
def db_copy(
    source: str = typer.Argument(..., help="Il database da cui copiare: file SQLite (es. pachimud.db) o URL."),
    cfg_path: str = "pachimud.yaml",
    replace: bool = typer.Option(False, "--replace", help="Svuota prima le tabelle della destinazione."),
) -> None:
    """Copia account e personaggi da SOURCE al database di pachimud.yaml (es. da SQLite a PostgreSQL). La destinazione
    deve avere le tabelle (`pachimud db init`) ed essere vuota."""

    result: dict[str, int] = {}

    def action(url: str) -> None:
        result.update(transfer.copy(source, url, replace=replace))

    _run_db(action, cfg_path)
    for table, count in result.items():
        typer.echo(f"{table}: {count} righe copiate")


@db_app.command("backup")
def db_backup(
    out_dir: Path = typer.Option(Path("backup"), "--out-dir", help="Cartella dei backup (creata se manca; `backup/` e' ignorata da git)."),
    cfg_path: str = "pachimud.yaml",
) -> None:
    """Copia il database di pachimud.yaml in OUT_DIR con data e ora nel nome: `pg_dump --format=custom` per PostgreSQL (ripristino
    con `pg_restore`), copia coerente del file per SQLite. Vedi docs/backup.md."""
    from .database.backup import backup  # in funzione: serve solo a questo comando

    done: list[Path] = []
    _run_db(lambda url: done.append(backup(url, out_dir)), cfg_path)
    typer.echo(f"Backup: {done[0]}")


@db_app.command("names")
def db_names(cfg_path: str = "pachimud.yaml") -> None:
    """Elenca i personaggi del database con un nome che `tables/names.yaml` (con gli strati della configurazione) ora vieta: creati
    prima del divieto, si riportano e basta, nessuno viene rinominato. Solo lettura."""
    import sqlalchemy as sa

    from .character.creation import forbidden_name
    from .config import tables
    from .database.database import create_engine

    async def names(url: str) -> list[str]:
        engine = create_engine(url)
        try:
            async with engine.connect() as conn:
                return list((await conn.execute(sa.text("select name from player_character order by name"))).scalars())
        finally:
            await engine.dispose()

    tables.apply_tables(roots_from_config(cfg_path)[0])
    found: list[str] = []
    _run_db(lambda url: found.extend(n for n in asyncio.run(names(url)) if forbidden_name(n)), cfg_path)
    for name in found:
        typer.echo(name)
    typer.echo(f"{len(found)} personaggi con un nome vietato.")


@db_app.command("promote")
def db_promote(
    name: str = typer.Argument(..., help="Il nome del personaggio (maiuscole indifferenti)."),
    level: int = typer.Argument(..., help="Il livello, in tutte le sue classi: da 1 a 60; sopra 50 e' immortale."),
    cfg_path: str = "pachimud.yaml",
) -> None:
    """Porta un personaggio a LEVEL in tutte le sue classi (`level`, `class_levels` ed esperienza come `advance`; non punti ferita, mana
    o pratiche): serve per il primo immortale. Il personaggio deve essere fuori dal gioco, o il prossimo salvataggio rimette i valori
    di prima. Non abbassa livelli. Vedi docs/gestione-server.md, «Il primo immortale»."""
    from .character.classes.schema.loader_class import LoaderClass
    from .config.layers import load_layered
    from .database.promote import promote

    classes = load_layered(roots_from_config(cfg_path)[0], "classes", "class_id")
    exp_tables = {cid: LoaderClass.model_validate(data).exp_per_level for cid, data in classes.items()}
    changes: list[str] = []
    _run_db(lambda url: changes.extend(asyncio.run(promote(url, name, level, exp_tables))), cfg_path)
    for line in changes or [f"{name}: niente da cambiare."]:
        typer.echo(line)
    typer.echo("Se il personaggio e' in gioco (anche caduto senza quit) il prossimo salvataggio lo riporta a prima: esci con quit e rifai.")


@app.command("json-schema")
def json_schema(
    out_dir: Path = typer.Option(
        DEFAULT_OUT_DIR, "--out", "-o", help="Cartella di destinazione dei .json."
    ),
    cfg_path: str | None = typer.Option(None, "--cfg-path", help="Una configurazione: gli schemi comprendono i campi delle sue `extensions` (senza, solo il nucleo)."),
) -> None:
    """Rigenera i JSON Schema degli YAML dai modelli Pydantic."""
    if cfg_path:
        from pachimud.extensions import load_extensions  # in funzione: serve solo a chi carica le estensioni

        load_extensions(roots_from_config(cfg_path)[1]["extensions"])
    for path in export_json_schemas(out_dir):
        typer.echo(path)


@app.command()
def validate(
    cfg_path: str = typer.Option("pachimud.yaml", "--cfg-path", help="La configurazione: da li' si ricavano gli strati di contenuti (senza file valgono solo quelli del pacchetto)."),
    as_json: bool = typer.Option(False, "--json", help="Stampa il rapporto in JSON."),
    strict: bool = typer.Option(False, "--strict", help="Anche gli avvisi fanno uscire con 1, e si segnalano i flag validi che il gioco non legge ancora (`flag-inert`) e le uscite verso altre zone."),
    report_zones: bool = typer.Option(False, "--report", help="In fondo stampa un riepilogo per zona (stanze, mob, oggetti, porte, passaggi segreti, mob per livello)."),
) -> None:
    """Valida tutti i contenuti (classi, razze, skill, zone, tabelle, cataloghi) come li carica il server, senza avviarlo ne' toccare il
    database; riporta tutti i problemi con file e riga. Esce con 1 se trova errori (con `--strict` anche avvisi)."""

    roots, extras = roots_from_config(cfg_path)
    report = validate_content(roots, extras["default_language"], extras["extensions"], extras["start_room"], inert=strict, options=extras["validate"],
                             triggers=extras["triggers"])
    if Path(cfg_path).is_file():  # i refusi nelle chiavi di `pachimud.yaml` (`databse_url`) si ignorerebbero in silenzio
        report.unknown_keys(Path(cfg_path), [PachimudConfig], read_raw_config(cfg_path))
    if as_json:
        typer.echo(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        for issue in sorted(report.issues, key=lambda i: (i.level != "error", i.file or "", i.line or 0, i.code)):
            typer.echo(issue.format())
        typer.echo(f"{len(report.errors)} errori, {len(report.warnings)} avvisi ({len(roots)} strati di contenuti).")
        if report_zones:

            typer.echo(format_summary(report.summary))
    raise typer.Exit(0 if report.ok(strict) else 1)


@app.command()
def doctor(
    cfg_path: str = typer.Option("pachimud.yaml", "--cfg-path", help="La configurazione da controllare."),
) -> None:
    """Controlla l'ambiente prima di avviare il server: configurazione, contenuti, database (raggiungibile, all'ultima versione),
    porta, cartelle scrivibili e strumenti esterni. Non avvia e non scrive niente; esce con 1 se trova errori."""
    from .doctor import ERROR, run  # in funzione: importa contenuti e database, inutili agli altri comandi

    checks = run(cfg_path)
    for check in checks:
        typer.echo(check.format())
    raise typer.Exit(1 if any(c.level == ERROR for c in checks) else 0)


@app.command("new")
def new_content(
    kind: str = typer.Argument(..., help="Cosa creare: world (tre stanze per cominciare, e pachimud.yaml se manca), zone, race, class, skill, object, mob, room, shop o command."),
    ident: str | None = typer.Argument(None, help="L'id (zone, race, class, skill; per world facoltativo, di serie `inizio`), il nome (command) o il vnum (object, mob, room, shop)."),
    into: Path | None = typer.Option(None, "--into", help="Cartella di contenuti in cui scrivere (default: `definition_path` della configurazione)."),
    cfg_path: str = typer.Option("pachimud.yaml", "--cfg-path", help="La configurazione, per gli strati di contenuti in cui cercare id e vnum gia' usati."),
    zone: str | None = typer.Option(None, "--zone", help="La zona (cartella in zones/) di un oggetto, un mob o una stanza."),
    vnum: int | None = typer.Option(None, "--vnum", help="Il vnum di una zona."),
    bottom: int | None = typer.Option(None, "--bottom", help="Primo vnum delle stanze di una zona (default: vnum*100)."),
    top: int | None = typer.Option(None, "--top", help="Ultimo vnum delle stanze di una zona (default: bottom+99)."),
    name: str | None = typer.Option(None, "--name", help="Il nome mostrato."),
    obj_type: str = typer.Option("TRASH", "--type", help="Il tipo di un oggetto (WEAPON, ARMOR, FOOD, DRINKCON, LIGHT, CONTAINER...) o di un comando (toggle, move, position, text)."),
    force: bool = typer.Option(False, "--force", help="Rifa' i file di un contenuto che esiste gia' in --into (un id o un vnum di un altro file resta rifiutato)."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Stampa cosa farebbe senza scrivere nulla."),
) -> None:
    """Crea i file YAML modello di un contenuto nel posto giusto di una cartella di contenuti, rifiutando id e vnum gia' usati in
    qualunque strato; poi li valida. `shop` stampa il blocco da incollare nel mob."""

    if kind == "world":
        ident = ident or "inizio"
    elif not ident:
        typer.echo(f"Errore: `new {kind}` vuole un id o un vnum", err=True)
        raise typer.Exit(2)
    roots, extras = roots_from_config(cfg_path)
    config = Path(cfg_path).resolve()
    target = (into or config.parent / extras["definition_path"]).resolve()
    if target not in [r.resolve() for r in roots]:
        roots.append(target)
    index = validate_content(roots, extras["default_language"]).index
    try:
        plan = plan_new(kind, ident, target, index, zone=zone, vnum=vnum, bottom=bottom, top=top, name=name, obj_type=obj_type, force=force,
                        config=config, start_room=extras["start_room"])
        if plan.stdout:
            typer.echo(plan.stdout, nl=False)
            return
        if dry_run:
            for path, text in {**plan.files, **plan.edits}.items():
                typer.echo(f"--- {path}{' (voce in coda)' if path in plan.edits else ''}\n{text}")
            return
        written = apply_plan(plan, force)
    except ScaffoldError as exc:
        typer.echo(f"Errore: {exc}", err=True)
        raise typer.Exit(1) from None
    for path in written:
        typer.echo(f"scritto {path}")
    for note in plan.notes:
        typer.echo(f"da fare: {note}")
    mine = {str(p) for p in written}
    problems = [i for i in validate_content(roots, extras["default_language"]).issues if i.file in mine]
    for issue in problems:
        typer.echo(issue.format())
    raise typer.Exit(1 if any(i.level == "error" for i in problems) else 0)


def _unwrap_help(group: typer.Typer) -> None:
    """Il testo d'aiuto di ogni comando (da docstring) senza gli a capo scritti a mano nei paragrafi: Typer li terrebbe cosi' com'e', a meta' frase."""
    for info in group.registered_commands:
        if info.help is None and info.callback is not None and info.callback.__doc__:
            paragraphs = inspect.cleandoc(info.callback.__doc__).split("\n\n")
            info.help = "\n\n".join(" ".join(p.split()) for p in paragraphs)
    for sub in group.registered_groups:
        if sub.typer_instance is not None:
            _unwrap_help(sub.typer_instance)


_unwrap_help(app)


def cli() -> None:
    """Espone i comandi Typer come console script; un problema di configurazione e' una riga e l'uscita 1, non un traceback."""
    try:
        app()
    except ConfigError as exc:
        typer.echo(f"Errore: {exc}", err=True)
        raise SystemExit(1) from None


if __name__ == "__main__":
    cli()
