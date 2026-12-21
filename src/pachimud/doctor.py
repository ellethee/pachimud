"""`pachimud doctor`: i controlli d'ambiente da fare prima di avviare il server.

Configurazione, contenuti, database (raggiungibile e all'ultima versione), porta, cartelle scrivibili e strumenti esterni. Non
avvia niente e non scrive niente (il database si legge soltanto): ogni controllo da' una riga `OK`, `AVVISO` o `ERRORE`, con il
rimedio quando c'e'."""

from __future__ import annotations

import asyncio
import os
import shutil
import socket
from dataclasses import dataclass
from pathlib import Path

import sqlalchemy as sa
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from pachimud.config.loader import ConfigError, load_pachimud_config, read_raw_config
from pachimud.config.schema.pachimud import PachimudConfig
from pachimud.content.keycheck import unknown_keys
from pachimud.content.validate import roots_from_config, validate_content
from pachimud.database.database import create_engine
from pachimud.database.migrate import alembic_config

OK, WARNING, ERROR = "OK", "AVVISO", "ERRORE"
DB_TIMEOUT = 10.0
"""Secondi di attesa del database: un host che non risponde non deve bloccare il controllo."""


@dataclass(frozen=True)
class Check:
    """Il risultato di un controllo: livello (`OK`, `AVVISO`, `ERRORE`), cosa si e' controllato, esito e rimedio."""

    level: str
    what: str
    detail: str
    hint: str = ""

    def format(self) -> str:
        """La riga da stampare."""
        return f"{self.level:<7} {self.what:<14} {self.detail}" + (f"\n{'':<23}-> {self.hint}" if self.hint else "")


def check_config(cfg_path: str) -> tuple[list[Check], PachimudConfig | None]:
    """La configurazione si legge e si valida; le chiavi sconosciute sono avvisi. Senza configurazione valida non si va oltre."""
    try:
        cfg = load_pachimud_config(cfg_path)
        raw = read_raw_config(cfg_path)
    except ConfigError as exc:
        return [Check(ERROR, "configurazione", str(exc))], None
    checks = [Check(OK, "configurazione", str(Path(cfg_path).resolve()))]
    for loc, key, close in unknown_keys([PachimudConfig], raw):
        hint = f"forse volevi '{close}'?" if close else "la chiave viene ignorata"
        checks.append(Check(WARNING, "configurazione", f"chiave sconosciuta '{'.'.join(map(str, loc))}'", hint))
    return checks, cfg


def check_content(cfg_path: str) -> Check:
    """I contenuti di tutti gli strati, come li valida `pachimud validate` (compresa la stanza di partenza)."""
    roots, extras = roots_from_config(cfg_path)
    report = validate_content(roots, extras["default_language"], extras["extensions"], extras["start_room"],
                              options=extras["validate"], triggers=extras["triggers"])
    detail = f"{len(report.errors)} errori, {len(report.warnings)} avvisi ({len(roots)} strati)"
    if report.errors:
        return Check(ERROR, "contenuti", detail, "`pachimud validate` li elenca con file e riga")
    if report.warnings:
        return Check(WARNING, "contenuti", detail, "`pachimud validate` li elenca con file e riga")
    return Check(OK, "contenuti", detail)


def _schema_state(conn: sa.Connection) -> tuple[bool, str | None]:
    """(il database ha tabelle, la versione dello schema segnata o `None`)."""
    tables = sa.inspect(conn).get_table_names()
    revision = MigrationContext.configure(conn).get_current_revision() if "alembic_version" in tables else None
    return bool(tables), revision


async def _db_state(url: str) -> tuple[bool, str | None]:
    """`_schema_state` del database a `url`, col driver asincrono."""
    engine = create_engine(url)
    try:
        async with engine.connect() as conn:
            return await conn.run_sync(_schema_state)
    finally:
        await engine.dispose()


def _sqlite_state(url: sa.URL) -> tuple[bool, str | None]:
    """`_schema_state` di un database SQLite, col driver sincrono: se il file non si apre aiosqlite chiude senza aspettare il suo
    thread, che poi trova il loop chiuso e stampa un traceback `Event loop is closed`."""
    engine = sa.create_engine(url.set(drivername="sqlite"))
    try:
        with engine.connect() as conn:
            return _schema_state(conn)
    finally:
        engine.dispose()


def _missing_sqlite_file(url: sa.URL) -> Check | None:
    """L'esito per un file SQLite che non c'e' (aprirlo lo creerebbe vuoto), o `None` se il database si puo' aprire."""
    if url.get_backend_name() != "sqlite" or url.database in (None, "", ":memory:") or "uri" in url.query:
        return None
    path = Path(str(url.database)).resolve()
    if path.exists():
        return None
    if path.parent.is_dir():
        return Check(WARNING, "database", f"{path} non esiste", "`pachimud db init` lo crea; se doveva esserci, controlla `database_url`")
    return Check(ERROR, "database", f"{path} non esiste, e nemmeno la sua cartella", "controlla `database_url`")


async def schema_problem(database_url: str) -> str | None:
    """Perche' il database non e' pronto per `serve` (non esiste, e' vuoto o ha uno schema di un'altra versione), con il rimedio; `None` se
    e' all'ultima versione. Un guasto di rete o di driver non e' di questo controllo: lo riporta l'avvio."""
    url = sa.engine.make_url(database_url)
    if missing := _missing_sqlite_file(url):  # aprirlo lo creerebbe vuoto
        return f"{missing.detail}: {missing.hint}"
    try:
        has_tables, revision = await asyncio.wait_for(_db_state(database_url), DB_TIMEOUT)
    except Exception:  # noqa: BLE001 - database spento o password sbagliata: l'avvio dara' l'errore del driver
        return None
    head = ScriptDirectory.from_config(alembic_config(database_url)).get_current_head()
    if not has_tables:
        return "il database e' vuoto: `pachimud db init` crea le tabelle"
    if revision != head:
        return f"il database ha lo schema {revision or 'non segnato'}, quello attuale e' {head}: `pachimud db upgrade`"
    return None


def check_database(cfg: PachimudConfig) -> list[Check]:
    """Il database risponde e ha lo schema all'ultima versione (senza tabelle: `db init`; versione vecchia: `db upgrade`)."""
    url = sa.engine.make_url(cfg.database_url)
    shown = url.render_as_string(hide_password=True)
    if missing := _missing_sqlite_file(url):
        return [missing]
    try:
        if url.get_backend_name() == "sqlite":
            has_tables, revision = _sqlite_state(url)
        else:
            has_tables, revision = asyncio.run(asyncio.wait_for(_db_state(cfg.database_url), DB_TIMEOUT))
    except Exception as exc:  # noqa: BLE001 - qualunque guasto di rete o di driver e' lo stesso esito: non si raggiunge
        reason = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
        return [Check(ERROR, "database", f"{shown}: {type(exc).__name__}: {reason}", "controlla `database_url` e che il database sia acceso")]
    checks = [Check(OK, "database", f"raggiungibile ({shown})")]
    head = ScriptDirectory.from_config(alembic_config(cfg.database_url)).get_current_head()
    if not has_tables:
        checks.append(Check(WARNING, "schema", "il database e' vuoto", "`pachimud db init` crea le tabelle"))
    elif revision != head:
        checks.append(Check(ERROR, "schema", f"versione {revision or 'non segnata'}, quella attuale e' {head}", "`pachimud db upgrade`"))
    else:
        checks.append(Check(OK, "schema", f"all'ultima versione ({head})"))
    return checks


def check_port(cfg: PachimudConfig) -> Check:
    """La porta di ascolto e' libera. Occupata e' un avviso: puo' essere proprio questo server, gia' acceso."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((cfg.host, cfg.port))
        except OSError as exc:
            return Check(WARNING, "porta", f"{cfg.host}:{cfg.port} non disponibile: {exc.strerror}",
                         "se non e' questo server, cambia `port`; sotto la 1024 serve un utente con il permesso")
    return Check(OK, "porta", f"{cfg.host}:{cfg.port} libera")


def _writable(path: Path) -> bool:
    """`path` si puo' scrivere (o creare, se non esiste ancora: conta la cartella che lo conterrebbe)."""
    probe = path if path.exists() else path.resolve().parent
    return os.access(probe, os.W_OK)


def check_folders(cfg: PachimudConfig) -> list[Check]:
    """Il file di log e la cartella delle segnalazioni (relativi alla cartella da cui parte il server) si possono scrivere."""
    targets = {"log": Path(str(cfg.logging.get("file", "app.log"))), "segnalazioni": Path(cfg.reports_dir)}
    return [Check(OK if _writable(p) else ERROR, what, str(p.resolve()), "" if _writable(p) else "il server non potra' scriverci")
            for what, p in targets.items()]


def check_tools(cfg: PachimudConfig) -> list[Check]:
    """`pg_dump` serve ai backup di PostgreSQL (`pachimud db backup`)."""
    if not cfg.database_url.startswith("postgresql") or shutil.which("pg_dump"):
        return []
    return [Check(WARNING, "strumenti", "`pg_dump` non c'e' nel PATH", "serve a `pachimud db backup` (stessa major del server o piu' nuovo)")]


def run(cfg_path: str) -> list[Check]:
    """Tutti i controlli, nell'ordine in cui conviene leggerli."""
    checks, cfg = check_config(cfg_path)
    if cfg is None:
        return checks
    return [*checks, check_content(cfg_path), *check_database(cfg), check_port(cfg), *check_folders(cfg), *check_tools(cfg)]
