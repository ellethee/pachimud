"""Canale `livectl` v1: handshake, lettura, reset e reload di zona su un server vero."""

import asyncio
import json
import os
from pathlib import Path

import pytest

from pachimud.server.livectl import LivectlServer
from pachimud.server.pachimud_server import PachimudServer

TOKEN = "a" * 64
ROOT = Path(__file__).parent.parent


class Client:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.r, self.w, self.n = reader, writer, 0

    async def raw(self, line: bytes) -> dict:
        self.w.write(line)
        await self.w.drain()
        return json.loads(await self.r.readline())

    async def call(self, cmd: str, **params) -> dict:
        self.n += 1
        return await self.raw(json.dumps({"id": self.n, "cmd": cmd, "params": params}).encode() + b"\n")


@pytest.fixture
async def live(tmp_path, monkeypatch, cfg_path):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("LIVECTL_TOKEN", TOKEN)
    srv = PachimudServer(cfg_path)
    srv.cfg.livectl.socket_path = str(tmp_path / "live.sock")
    srv.cfg.livectl.allow_write = True
    server = LivectlServer(srv)
    assert await server.start()
    assert "LIVECTL_TOKEN" not in os.environ
    yield srv, server
    await server.stop()


async def connect(server: LivectlServer, hello: bool = True) -> Client:
    c = Client(*await asyncio.open_unix_connection(server.cfg.socket_path))
    if hello:
        r = await c.call("hello", protocols=[1], token=TOKEN, client="test", actor="t")
        assert r["ok"], r
    return c


async def test_hello_and_auth(live):
    _, server = live
    c = await connect(server, hello=False)
    assert (await c.call("ping"))["error"]["code"] == "auth_required"
    assert (await c.call("hello", protocols=[1], token="x" * 64))["error"]["code"] == "auth_failed"
    r = await c.call("hello", protocols=[1], token=TOKEN)
    assert r["result"]["mud"]["kind"] == "pachimud"
    assert {"ping", "who", "zone.reset", "zone.reload"} <= set(r["result"]["commands"])


async def test_strict_parsing(live):
    _, server = live
    c = await connect(server)
    assert (await c.raw(b'{"id":1,"cmd":"ping","params":{"x":1.5}}\n'))["error"]["code"] == "bad_json"
    c = await connect(server)
    assert (await c.raw(b'{"id":1,"id":2,"cmd":"ping"}\n'))["error"]["code"] == "bad_json"
    c = await connect(server)
    assert (await c.call("ping", extra=1))["error"]["code"] == "bad_params"
    assert (await c.call("nope"))["error"]["code"] == "unknown_command"
    c = await connect(server)
    assert (await c.raw(b"x" * 5000 + b"\n"))["error"]["code"] == "line_too_long"


async def test_write_disabled_hides_commands(live):
    _, server = live
    server.cfg.allow_write = False
    c = await connect(server)
    assert (await c.call("zone.reset", zone=400))["error"]["code"] == "command_disabled"


async def test_zone_reset_and_reload(live):
    srv, server = live
    c = await connect(server)
    zones = (await c.call("zone.list"))["result"]["zones"]
    assert any(z["num"] == 400 for z in zones)
    assert (await c.call("zone.reload", vnum=400))["result"]["rooms"] == 47
    mobs = (await c.call("instances.list", mobVnum=400000))["result"]["instances"]
    assert len(mobs) == 2
    for _ in range(2):  # un reset non accumula doppioni
        assert (await c.call("zone.reset", zone=400))["result"]["executed"]
    assert len((await c.call("instances.list", mobVnum=400000))["result"]["instances"]) == 2
    srv.quest_book, srv.transport_lines = "vecchio", "vecchio"  # letti dai file di zona: la ricarica li fa rileggere
    assert (await c.call("zone.reload", vnum=400))["result"]["mobs"] == len(srv.zone_manager.zones[400].mobs)
    assert srv.quest_book is None and srv.transport_lines is None
    assert (await c.call("zone.reset", zone=999))["error"]["code"] == "not_found"
    assert (await c.call("who"))["result"]["count"] == 0
    assert (await c.call("player.get", name="Nessuno"))["error"]["code"] == "not_found"


async def test_failed_reload_keeps_zone_and_zone_instances(live, monkeypatch):
    srv, server = live
    c = await connect(server)
    assert (await c.call("zone.reload", vnum=400))["ok"]
    before = (await c.call("instances.list", zoneVnum=400))["result"]
    assert before["count"] > 0
    def boom(_zone):
        raise ValueError("yaml rotto")
    monkeypatch.setattr(srv.mob_manager, "load_zone_mobs", boom)
    assert (await c.call("zone.reload", vnum=400))["error"]["code"] == "reload_failed"
    assert (await c.call("instances.list", zoneVnum=400))["result"] == before
    assert len(srv.zone_manager.zones[400].rooms) == 47


async def test_content_validate_and_hello_features(live):
    srv, server = live
    c = await connect(server)
    hello = await c.call("hello", protocols=[1], token=TOKEN)
    assert {"content.validate", "content.reload", "board.list", "board.delete", "board.clear"} <= set(hello["result"]["features"]) <= set(hello["result"]["commands"]) | {"content.validate", "content.reload"}
    r = (await c.call("content.validate"))["result"]
    assert {"ok", "errors", "warnings", "issues"} <= set(r)
    assert all({"severity", "code", "file", "line", "message"} <= set(i) for i in r["issues"])
    assert (await c.call("content.validate", strict=1))["error"]["code"] == "bad_params"


async def test_content_reload_hot_adds_content_and_is_all_or_nothing(live, tmp_path):
    from pachimud.content.scaffold import apply_plan, plan_new
    from pachimud.content.validate import validate_content

    srv, server = live
    c = await connect(server)
    extra = tmp_path / "extra"
    index = validate_content(srv.cfg.definition_roots, "en").index
    for kind, ident in (("race", "gnoll"), ("skill", "provaskill")):
        apply_plan(plan_new(kind, ident, extra, index))
    srv.cfg.extra_definition_paths = [*srv.cfg.extra_definition_paths, str(extra)]
    assert "gnoll" not in srv.race_manager.races
    r = (await c.call("content.reload", kind="races"))["result"]
    assert r["ok"] and "gnoll" in r["reloaded"]["races"] and "gnoll" in srv.race_manager.races
    assert "provaskill" not in srv.skill_manager.skills
    assert "provaskill" in (await c.call("content.reload", kind="all"))["result"]["reloaded"]["skills"]
    assert "provaskill" in srv.skill_manager.skills
    before = set(srv.race_manager.races)
    broken = extra / "races" / "gnoll.yaml"
    broken.write_text("race_id: gnoll\nname: [\n", encoding="utf-8")
    e = (await c.call("content.reload", kind="all"))["error"]
    assert e["code"] == "reload_failed" and e["params"]["errors"] and set(srv.race_manager.races) == before
    assert "provaskill" in srv.skill_manager.skills
    assert (await c.call("content.reload", kind="zones"))["error"]["code"] == "bad_params"


async def test_content_reload_socials(live, tmp_path):
    srv, server = live
    c = await connect(server)
    from pachimud.command.registry import COMMANDS

    extra = tmp_path / "extra" / "tables"
    extra.mkdir(parents=True)
    (extra / "socials.yaml").write_text("provasocial:\n  aliases: []\n  position: resting\n  messages:\n    en:\n      no_arg: ciao\n", encoding="utf-8")
    srv.cfg.extra_definition_paths = [*srv.cfg.extra_definition_paths, str(tmp_path / "extra")]
    assert "provasocial" not in COMMANDS
    r = (await c.call("content.reload", kind="socials"))["result"]
    assert "provasocial" in r["reloaded"]["socials"] and "provasocial" in COMMANDS and "kiss" in COMMANDS
    assert (await c.call("content.reload", kind="socials"))["ok"]  # una seconda volta non duplica ne' perde comandi



async def test_content_reload_commands_applies_the_layers_all_or_nothing(live, tmp_path):
    """`content.reload kind=commands` rilegge `definitions/commands` degli strati; un file rotto non cambia nulla."""
    from pachimud.command.registry import COMMANDS

    srv, server = live
    c = await connect(server)
    folder = tmp_path / "extra" / "commands"
    folder.mkdir(parents=True)
    layer = folder / "prova.yaml"
    layer.write_text("commands:\n  reloadlocale: {min_level: 52}\n", encoding="utf-8")
    srv.cfg.extra_definition_paths = [*srv.cfg.extra_definition_paths, str(tmp_path / "extra")]
    before = COMMANDS["reloadlocale"].min_level
    assert before != 52
    r = (await c.call("content.reload", kind="commands"))["result"]
    assert r["ok"] and "commands" in r["reloaded"] and COMMANDS["reloadlocale"].min_level == 52
    layer.write_text("commands: [\n", encoding="utf-8")
    e = (await c.call("content.reload", kind="commands"))["error"]
    assert e["code"] == "reload_failed" and e["params"]["errors"] and COMMANDS["reloadlocale"].min_level == 52
    layer.write_text("commands:\n  reloadlocale: {min_level: [1]}\n", encoding="utf-8")  # YAML valido, voce fuori schema
    e = (await c.call("content.reload", kind="commands"))["error"]
    assert e["code"] == "reload_failed" and "min_level" in e["params"]["errors"][0]["message"] and COMMANDS["reloadlocale"].min_level == 52
    layer.unlink()
    assert (await c.call("content.reload", kind="all"))["ok"] and COMMANDS["reloadlocale"].min_level == before


async def test_content_reload_tables_installs_the_catalogs_all_or_nothing(live, tmp_path):
    """`content.reload kind=tables` rilegge anche i cataloghi di `tables/` (flag, tipi d'attacco...); uno strato rotto non cambia nulla."""
    from pachimud.fight.messages import ATTACKS

    srv, server = live
    c = await connect(server)
    extra = tmp_path / "extra" / "tables"
    extra.mkdir(parents=True)
    (extra / "attacks.yaml").write_text("attacks: {15: zap}\n", encoding="utf-8")
    srv.cfg.extra_definition_paths = [*srv.cfg.extra_definition_paths, str(tmp_path / "extra")]
    r = (await c.call("content.reload", kind="tables"))["result"]
    assert "attacks" in r["reloaded"]["tables"] and ATTACKS[15] == "zap"
    (extra / "attacks.yaml").write_text("attacks: {16: [rotto]}\n", encoding="utf-8")
    assert (await c.call("content.reload", kind="tables"))["error"]["code"] == "reload_failed"
    assert ATTACKS[15] == "zap" and 16 not in ATTACKS

async def test_board_ops_keep_cache_and_db_in_step(live):
    """`board.delete` e `board.clear` toccano anche la copia in memoria: i giocatori non vedono piu' i messaggi e si puo' scrivere ancora."""
    from contextlib import asynccontextmanager

    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    import pachimud.messages.models  # noqa: F401
    from pachimud.database.base import Base
    from pachimud.messages.boards import store
    from pachimud.messages.models import BoardMessage

    srv, server = live
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def get_session():
        async with factory() as session:
            yield session

    srv.get_session = get_session
    boards = store(srv)
    await boards.ensure_loaded(srv)  # come fa il gioco prima di ogni scrittura
    ids = [(await boards.add(srv, "b1", "ann", f"t{i}", "x")).id for i in range(3)]
    await boards.add(srv, "b2", "bob", "altra", "x")
    c = await connect(server)
    assert (await c.call("board.list"))["result"] == [{"board_id": "b1", "count": 3}, {"board_id": "b2", "count": 1}]
    assert (await c.call("board.delete", board_id="b1", id=ids[1]))["result"] == {"ok": True, "board_id": "b1", "id": ids[1], "remaining": 2}
    assert [m.title for m in boards.messages("b1")] == ["t0", "t2"]
    assert (await c.call("board.delete", board_id="b1", id=ids[1]))["error"]["code"] == "not_found"
    assert (await c.call("board.delete", board_id="b2", id=ids[0]))["error"]["code"] == "not_found"  # id di un'altra bacheca
    assert (await c.call("board.clear", board_id="b1"))["result"] == {"ok": True, "board_id": "b1", "removed": 2}
    assert boards.messages("b1") == []
    async with get_session() as session:
        assert (await session.execute(select(func.count()).select_from(BoardMessage).where(BoardMessage.board_id == "b1"))).scalar_one() == 0
        assert (await session.execute(select(func.count()).select_from(BoardMessage))).scalar_one() == 1
    await boards.add(srv, "b1", "ann", "nuovo", "x")  # dopo lo svuotamento si scrive ancora
    assert [m.title for m in boards.messages("b1")] == ["nuovo"]
    assert (await c.call("board.delete", board_id="b1"))["error"]["code"] == "bad_params"
    await engine.dispose()


async def test_zone_reload_failure_reports_file_and_line(live):
    srv, server = live
    c = await connect(server)
    assert (await c.call("zone.reload", vnum=400))["ok"]
    zone = srv.zone_manager.zones[400]
    room_file = next(f for p in zone.paths for f in sorted(p.rglob("room*.yaml")))
    original = room_file.read_text(encoding="utf-8")
    try:
        room_file.write_text(original + "\n  - vnum: [\n", encoding="utf-8")
        e = (await c.call("zone.reload", vnum=400))["error"]
    finally:
        room_file.write_text(original, encoding="utf-8")
    assert e["code"] == "reload_failed" and e["params"]["zone"] == 400
    errs = e["params"]["errors"]
    assert errs and all({"severity", "code", "message", "file", "line"} <= set(i) for i in errs)
    assert any(i["file"] and i["file"].endswith(room_file.name) and i["line"] for i in errs)
    assert len(srv.zone_manager.zones[400].rooms) == 47


async def test_perf_stats_reads_and_resets_the_ticker_timings(live):
    from pachimud.server.tick import BUDGET_MS, Ticker

    srv, server = live
    c = await connect(server)
    empty = (await c.call("perf.stats"))["result"]
    assert empty["timings"] == {} and empty["budget_ms"] == BUDGET_MS and empty["world"]["players"] == 0
    srv.ticker = Ticker(srv)
    srv.ticker.timings["violence"].add(2.0)
    srv.ticker.timings["violence"].add(80.0)
    r = (await c.call("perf.stats", reset=True))["result"]
    assert r["timings"]["violence"] == {"count": 2, "mean_ms": 41.0, "p95_ms": 2.0, "max_ms": 80.0, "over_budget": 1}
    assert (await c.call("perf.stats"))["result"]["timings"] == {}  # azzerate dopo la lettura
    assert (await c.call("perf.stats", reset=1))["error"]["code"] == "bad_params"
    # le metriche del server (`server/metrics.py`): le stesse chiavi della riga `Metriche:` del log; `reset` non le tocca
    srv.linkdead["Bo"] = (None, 0.0)
    m = r["metrics"]
    assert {"uptime_s", "players", "linkdead", "peak_players", "commands", "command_errors", "logins", "login_failures", "saves",
            "save_failures", "last_save_age_s", "pulse_p95_ms", "lag_p95_ms", "slow_pulses", "rss_mb"} == set(m)
    assert m["players"] == 0 and m["uptime_s"] >= 0 and m["pulse_p95_ms"] is None  # misure azzerate: niente pulse
    assert (await c.call("perf.stats"))["result"]["metrics"]["linkdead"] == 1
    assert (await c.call("info"))["result"]["players"]["linkdead"] == 1
    srv.connecting = 2
    assert (await c.call("info"))["result"]["players"]["connecting"] == 2
