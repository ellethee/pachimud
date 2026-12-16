"""`pachimud doctor`: i controlli d'ambiente (configurazione, database, porta, cartelle) e la riga di ogni esito."""

import socket
import sqlite3
from pathlib import Path

import pytest

import yaml
from typer.testing import CliRunner

from pachimud import app
from pachimud.config import load_pachimud_config
from pachimud.database import migrate
from pachimud.doctor import ERROR, OK, WARNING, check_config, check_database, check_folders, check_port, run

WORLD = Path(__file__).parent.parent / "definitions"


def cfg_file(tmp_path: Path, **extra: object) -> Path:
    """Una configurazione minima su un database SQLite del test, con il mondo di prova del repository."""
    values = {"database_url": f"sqlite+aiosqlite:///{tmp_path / 'g.db'}", "definition_path": str(WORLD), "host": "127.0.0.1", "port": 0,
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


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")  # aiosqlite: con un file che non si apre il thread di connessione puo' scrivere a loop gia' chiuso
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
