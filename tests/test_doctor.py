"""`pachimud doctor`: i controlli d'ambiente (configurazione, database, porta, cartelle) e la riga di ogni esito."""

import asyncio
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import aiosqlite.core
import pytest

import yaml
from typer.testing import CliRunner

from pachimud import app
from pachimud.config import load_pachimud_config
from pachimud.database import migrate
from pachimud.doctor import ERROR, OK, WARNING, check_config, check_database, check_folders, check_port, run, schema_problem

WORLD = Path(__file__).parent.parent / "definitions"


def cfg_file(tmp_path: Path, **extra: object) -> Path:
    """Una configurazione minima su un database SQLite del test, con il mondo di prova del repository."""
    values = {"start_room": 400001, "database_url": f"sqlite+aiosqlite:///{tmp_path / 'g.db'}", "definition_path": str(WORLD), "host": "127.0.0.1", "port": 0, "extensions": ["pachimud.packs.classic"],
              "logging": {"file": str(tmp_path / "app.log")}, "reports_dir": str(tmp_path / "reports"), **extra}
    path = tmp_path / "pachimud.yaml"
    path.write_text(yaml.safe_dump(values), encoding="utf-8")
    return path


def levels(checks: list) -> dict[str, str]:
    """Livello per ogni controllo (l'ultimo vince, per le voci ripetute)."""
    return {c.what: c.level for c in checks}


def test_configurazione_rotta_o_mancante_e_un_errore_e_basta(tmp_path: Path) -> None:
    """Senza configurazione valida non si fa altro: una riga `ERRORE`."""
    checks = run(str(tmp_path / "manca.yaml"))
    assert [(c.level, c.what) for c in checks] == [(ERROR, "configurazione")] and "non trovata" in checks[0].detail


def test_refuso_nelle_chiavi_e_un_avviso_con_suggerimento(tmp_path: Path) -> None:
    """`databse_url` si ignorerebbe in silenzio: `doctor` lo dice."""
    path = cfg_file(tmp_path)
    path.write_text(path.read_text(encoding="utf-8") + "servr_name: x\n", encoding="utf-8")
    checks, cfg = check_config(str(path))
    assert cfg is not None and [(c.level, c.what) for c in checks] == [(OK, "configurazione"), (WARNING, "configurazione")]
    assert "servr_name" in checks[1].detail


def test_database_vuoto_avviso_poi_aggiornato_poi_versione_vecchia(tmp_path: Path) -> None:
    """Vuoto: `db init`; all'ultima versione: OK; con un'altra versione segnata: errore con `db upgrade`."""
    cfg = load_pachimud_config(cfg_file(tmp_path))
    (tmp_path / "g.db").touch()
    assert levels(check_database(cfg)) == {"database": OK, "schema": WARNING}
    migrate.init(cfg.database_url)
    assert levels(check_database(cfg)) == {"database": OK, "schema": OK}
    with sqlite3.connect(tmp_path / "g.db") as db:
        db.execute("UPDATE alembic_version SET version_num = 'vecchia'")
    schema = check_database(cfg)[1]
    assert schema.level == ERROR and "vecchia" in schema.detail and "db upgrade" in schema.hint


def test_database_irraggiungibile_e_un_errore_senza_password(tmp_path: Path) -> None:
    """Un percorso che non esiste: `ERRORE`, e nell'URL mostrato la password non c'e'."""
    cfg = load_pachimud_config(cfg_file(tmp_path, database_url="sqlite+aiosqlite:////non/esiste/g.db"))
    assert [c.level for c in check_database(cfg)] == [ERROR]
    cfg.database_url = "postgresql+asyncpg://u:segreto@127.0.0.1:1/x"
    (check,) = check_database(cfg)
    assert check.level == ERROR and "segreto" not in check.detail


def test_un_file_sqlite_che_non_esiste_e_un_avviso_e_non_viene_creato(tmp_path: Path) -> None:
    """Un refuso in `database_url` non deve lasciare un database vuoto col nome sbagliato ne' risultare `OK`."""
    path = tmp_path / "refuso.db"
    cfg = load_pachimud_config(cfg_file(tmp_path, database_url=f"sqlite+aiosqlite:///{path}"))
    (check,) = check_database(cfg)
    assert check.level == WARNING and "non esiste" in check.detail and "db init" in check.hint
    assert not path.exists()


def test_un_file_sqlite_che_non_si_apre_non_lascia_un_thread_sul_loop_chiuso(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Se il file non si apre aiosqlite chiude senza aspettare il suo thread, che poi trova il loop di `asyncio.run` chiuso e stampa un
    traceback `Event loop is closed`. Il ritardo in `stop` rende il caso certo invece che saltuario."""
    crashed: list[str] = []
    threads: list[threading.Thread] = []
    original = aiosqlite.core.Connection.stop

    def slow_stop(self: Any) -> Any:
        threads.append(self._thread)
        self._tx.put_nowait((None, lambda: time.sleep(0.2)))
        return original(self)

    monkeypatch.setattr(threading, "excepthook", lambda args: crashed.append(f"{args.exc_type.__name__}: {args.exc_value}"))
    monkeypatch.setattr(aiosqlite.core.Connection, "stop", slow_stop)
    cfg = load_pachimud_config(cfg_file(tmp_path, database_url=f"sqlite+aiosqlite:///{tmp_path}"))
    assert [c.level for c in check_database(cfg)] == [ERROR]
    for thread in threads:
        thread.join(5)
    assert crashed == []


def test_porta_occupata_e_un_avviso(tmp_path: Path) -> None:
    """Una porta gia' in ascolto: avviso (potrebbe essere questo stesso server); libera: OK."""
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        cfg = load_pachimud_config(cfg_file(tmp_path, port=busy.getsockname()[1]))
        assert check_port(cfg).level == WARNING
    assert check_port(cfg).level == OK


def test_cartelle_non_scrivibili_sono_errori(tmp_path: Path) -> None:
    """Il log e le segnalazioni in una cartella senza permesso di scrittura (o inesistente e non creabile)."""
    cfg = load_pachimud_config(cfg_file(tmp_path, reports_dir="/proc/non/si/crea"))
    assert levels(check_folders(cfg)) == {"log": OK, "segnalazioni": ERROR}


def test_comando_doctor_esce_con_1_se_ci_sono_errori(tmp_path: Path) -> None:
    """Un database che non si raggiunge: stampa le righe ed esce con 1; con il database a posto esce con 0."""
    runner = CliRunner()
    bad = cfg_file(tmp_path, database_url="sqlite+aiosqlite:////non/esiste/g.db")
    result = runner.invoke(app, ["doctor", "--cfg-path", str(bad)])
    assert result.exit_code == 1 and "ERRORE" in result.output
    good = cfg_file(tmp_path)
    migrate.init(load_pachimud_config(good).database_url)
    result = runner.invoke(app, ["doctor", "--cfg-path", str(good)])
    assert result.exit_code == 0 and "all'ultima versione" in result.output


def test_serve_vuole_un_database_pronto(tmp_path: Path) -> None:
    """`schema_problem`: file che non c'e' (e non viene creato), database vuoto, versione vecchia; `None` se e' all'ultima versione."""
    cfg = load_pachimud_config(cfg_file(tmp_path))
    problem = lambda: asyncio.run(schema_problem(cfg.database_url))  # noqa: E731
    assert "non esiste" in str(problem()) and not (tmp_path / "g.db").exists()
    (tmp_path / "g.db").touch()
    assert "db init" in str(problem())
    migrate.init(cfg.database_url)
    assert problem() is None
    with sqlite3.connect(tmp_path / "g.db") as db:
        db.execute("UPDATE alembic_version SET version_num = 'vecchia'")
    assert "vecchia" in str(problem()) and "db upgrade" in str(problem())


def test_serve_su_un_database_vuoto_si_ferma_con_una_riga(tmp_path: Path) -> None:
    """Senza `db init` `pachimud serve` esce con 1 e una riga che dice cosa fare, non con una pagina di errori SQL (processo a parte: il server e' uno per processo)."""
    path = cfg_file(tmp_path)
    (tmp_path / "g.db").touch()
    code = "import sys; sys.argv = ['pachimud', 'serve', '--cfg-path', sys.argv[1]]; from pachimud import cli; cli()"
    done = subprocess.run([sys.executable, "-c", code, str(path)], capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 1 and "db init" in done.stderr and "Traceback" not in done.stderr


def test_serve_senza_la_stanza_iniziale_si_ferma_con_una_riga(tmp_path: Path) -> None:
    """Il mondo non ha `start_room`: una riga che rimanda a `pachimud new world`, non il traceback dell'avvio."""
    path = cfg_file(tmp_path, start_room=999999)
    migrate.init(load_pachimud_config(path).database_url)
    code = "import sys; sys.argv = ['pachimud', 'serve', '--cfg-path', sys.argv[1]]; from pachimud import cli; cli()"
    done = subprocess.run([sys.executable, "-c", code, str(path)], capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 1 and "new world" in done.stderr and "Traceback" not in done.stderr

