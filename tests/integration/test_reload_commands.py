"""`content.reload` con `kind: commands` su un gioco vero: un giocatore collegato per telnet vede il cambiamento dei comandi senza riavviare."""

import asyncio
import json
from pathlib import Path

from pachimud.server.livectl import LivectlServer

from .harness import Client, Game

TOKEN = "t" * 40


async def _reload(path: str) -> dict:
    """Chiama `content.reload kind=commands` sul canale livectl (come fa l'editor) e ritorna la risposta."""
    r, w = await asyncio.open_unix_connection(path)
    reply: dict = {}
    for i, (cmd, params) in enumerate([("hello", {"protocols": [1], "token": TOKEN, "client": "test"}), ("content.reload", {"kind": "commands"})], 1):
        w.write(json.dumps({"id": i, "cmd": cmd, "params": params}).encode() + b"\n")
        await w.drain()
        reply = json.loads(await r.readline())
    w.close()
    return reply


async def _says(c: Client, line: str) -> str:
    """Manda `line` e ritorna cio' che il gioco risponde (fino a un secondo di silenzio)."""
    c.buffer = ""
    c.send(line)
    got = ""
    try:
        while True:
            got += await asyncio.wait_for(c.reader.read(4096), 1.0)
    except asyncio.TimeoutError:
        pass
    return got


async def test_reload_commands_changes_what_a_connected_player_can_do(game: Game, tmp_path: Path, monkeypatch) -> None:
    """Un file in uno strato alza il livello di `look`: il giocatore non puo' piu' usarlo; un file fuori schema non cambia nulla; tolto il file torna com'era."""
    monkeypatch.setenv("LIVECTL_TOKEN", TOKEN)
    srv = game.server
    srv.cfg.livectl.socket_path = str(tmp_path / "live.sock")
    srv.cfg.livectl.allow_write = True
    live = LivectlServer(srv)
    assert await live.start()
    layer = tmp_path / "layer"
    (layer / "commands").mkdir(parents=True)
    srv.cfg.extra_definition_paths = [*srv.cfg.extra_definition_paths, str(layer)]
    file = layer / "commands" / "prova.yaml"
    c = await Client.connect(game.port)
    try:
        await c.create_account_and_character("reloadacct", "Prova")
        assert "not experienced enough" not in await _says(c, "look")
        file.write_text("commands:\n  look: {min_level: 5}\n", encoding="utf-8")
        assert (await _reload(srv.cfg.livectl.socket_path))["ok"]
        assert "not experienced enough" in await _says(c, "look")
        file.write_text("commands:\n  look: {min_level: [5]}\n", encoding="utf-8")  # YAML valido, voce fuori schema
        reply = await _reload(srv.cfg.livectl.socket_path)
        assert reply["error"]["code"] == "reload_failed" and "min_level" in reply["error"]["params"]["errors"][0]["message"]
        assert "not experienced enough" in await _says(c, "look")
        file.unlink()
        assert (await _reload(srv.cfg.livectl.socket_path))["ok"]
        assert "not experienced enough" not in await _says(c, "look")
    finally:
        c.close()
        await live.stop()
