"""Osservabilita' sul server vero (docs/osservabilita.md): metriche, `world` degli immortali, comandi che falliscono; con `pachimud serve`
in un sottoprocesso anche la riga `Metriche:` del log e il controllo di salute di Docker (`HEALTHCHECK` del Dockerfile)."""

import asyncio
import json
import logging
import re
import signal
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from pachimud.command.registry import command
from pachimud.server.metrics import METRICS

from .harness import Client, Game
from .test_shutdown import Server, make_server  # noqa: F401  (la fixture del server in un sottoprocesso)

ROOT = Path(__file__).parents[2]


async def _join(game: Game, account: str, name: str, level: int = 1) -> Client:
    """Un giocatore nuovo in gioco (immortale con `level` > 50)."""
    c = await Client.connect(game.port)
    await c.create_account_and_character(account, name)
    if level > 1:
        next(p.character for p in game.server.pcs.values() if p.character.name == name).set_class_level("warrior", level)
    return c


async def test_counters_world_and_a_failing_command(game: Game, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch) -> None:
    @command("kaboom")
    def kaboom(character: object, *words: str) -> None:
        """Fallisce sempre (solo per i test)."""
        raise RuntimeError("guasto di prova")

    monkeypatch.setattr(METRICS, "alerted_at", float("-inf"))
    monkeypatch.setattr("pachimud.command.misc.version", lambda dist: f"9.9.9-{dist}")  # la versione viene dal pacchetto, non da una costante
    before = {k: getattr(METRICS, k) for k in ("commands", "command_errors", "logins", "login_failures", "saves")}
    odin = await _join(game, "odin", "Odin", level=51)
    ann = await _join(game, "ann", "Ann")
    wrong = await Client.connect(game.port)
    await wrong.say("Account name: ", "ann")
    await wrong.say("Password: ", "sbagliata")
    await wrong.expect("Wrong password.")
    wrong.close()

    with caplog.at_level(logging.ERROR, logger="pachimud.server.metrics"):
        ann.send("kaboom hunter2")
        await ann.expect("An error occurred while running the command.")
        alert = await odin.expect("details in the log.")
        ann.send("kaboom hunter2")  # entro il minuto: solo log e contatore
        await ann.expect("An error occurred while running the command.")
    assert "Sysmess:" in alert and "the command kaboom of Ann ended with an error" in alert
    errors = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert [r.getMessage() for r in errors] == ["Comando kaboom fallito per Ann"] * 2 and all(r.exc_info for r in errors)
    assert "RuntimeError: guasto di prova" in caplog.text and "hunter2" not in caplog.text

    ann.send("save")
    await ann.expect("engraved on the tablets")
    odin.send("world")
    text = re.sub(r"\x1b\[[\d;]*m", "", await odin.expect(" MB"))  # senza i colori
    assert "Sysmess" not in text  # il secondo errore non ha avvisato
    assert "PachiMud version 9.9.9-pachimud" in text
    assert "Players: 2 playing, 0 link dead" in text and "Lag index:" in text and "Up for 0:00:" in text
    assert re.search(r"Pulse: p95 [\d.]+ ms, lag p95 [\d.]+ ms, over 50.0 ms: \d+", text)
    assert METRICS.command_errors - before["command_errors"] == 2
    assert METRICS.commands - before["commands"] >= 4  # i due kaboom, save, world
    assert METRICS.logins - before["logins"] == 2 and METRICS.login_failures - before["login_failures"] == 1
    assert METRICS.saves - before["saves"] >= 1 and METRICS.peak_players >= 2
    ann.send("world")
    ann.send("save")
    mortal = re.sub(r"\x1b\[[\d;]*m", "", await ann.expect("engraved on the tablets"))
    assert "Lag index:" in mortal and "Players online: 2" in mortal
    assert "System flags" not in mortal and "Commands:" not in mortal  # flag e metriche solo agli immortali


def _healthcheck(port: int) -> int:
    """Il `HEALTHCHECK` del Dockerfile contro `port` (invece di 6001); ritorna il suo codice d'uscita."""
    cmd = json.loads(re.search(r"HEALTHCHECK [^\n]*\\\n\s*CMD (\[.*\])", (ROOT / "Dockerfile").read_text())[1])  # type: ignore[index]
    assert cmd[:2] == ["python", "-c"] and "6001" in cmd[2]
    return subprocess.run([sys.executable, "-c", cmd[2].replace("6001", str(port))], capture_output=True, timeout=30).returncode


async def test_metrics_log_line_and_docker_healthcheck(make_server: Callable[..., Server]) -> None:  # noqa: F811
    server = await make_server(logging={"level": "INFO", "metrics_interval": 1}).start()
    c = await Client.connect(server.port)
    await c.create_account_and_character("ann", "Ann")
    c.send("look")
    await c.expect("Stanza di prova")
    for _ in range(100):
        if re.search(r"Metriche: uptime_s=\d+ players=1 linkdead=0 peak_players=1 commands=[1-9]", server.output()):
            break
        await asyncio.sleep(0.05)
    line = next(ln for ln in server.output().splitlines() if "Metriche: " in ln and "players=1" in ln)
    assert " INFO " in line and "logins=1 login_failures=0" in line and re.search(r" rss_mb=\d+\.\d", line), line
    assert re.search(r"Comandi registrati: [1-9]\d+", server.output()) and "Registered command" not in server.output()

    assert await asyncio.to_thread(_healthcheck, server.port) == 0
    assert server.proc is not None
    server.proc.send_signal(signal.SIGSTOP)  # il processo vivo con la porta aperta, ma il loop fermo: come un gioco bloccato
    try:
        assert await asyncio.to_thread(_healthcheck, server.port) != 0
    finally:
        server.proc.send_signal(signal.SIGCONT)
    assert await asyncio.to_thread(_healthcheck, server.port) == 0

    assert await server.stop(signal.SIGTERM) == 0, server.output()
    out = server.output()
    tail = out[out.index("Arresto: tutto salvato"):]
    assert re.search(r"Metriche: .* saves=[1-9]", tail), tail  # l'ultima riga, dopo i salvataggi dell'arresto
    assert "Traceback" not in out and "ERROR" not in out
