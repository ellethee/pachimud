"""Prova di carico (F12.4): `pachimud serve` vero in un sottoprocesso e N client telnet simulati che giocano a ritmo umano.

Per ogni numero di client: un database nuovo (SQLite in una cartella temporanea, oppure con `--db postgres` un database usa-e-getta
`pachimud_ci_load_*` creato con `createdb` e cancellato alla fine, mai quello di lavoro), una config temporanea, il mondo di serie
(Ravnfjord, dove giocano i client, con `--dummies` fantocci da combattimento) piu' `--zones` zone sintetiche di `bench_perf.py`
caricate all'avvio (mob che vagano, reset con la scansione degli oggetti). I client creano account e personaggio, poi per
`--duration` secondi mandano un comando ogni ~`--think` secondi (movimento sulle uscite viste, look, say, inventario, punteggi,
who, combattimento coi fantocci, raccolta). Si misurano:

- i tempi dei pulse del server (livectl `perf.stats`: per handler, `pulse`, `lag`, `save_round`), azzerati dopo il riscaldamento;
- la latenza comando -> prompt vista dal client (p50/p95/p99);
- i reset delle zone (livectl `zone.reset`, tempo del giro sul socket) e l'arresto con tutti collegati (salva tutti);
- memoria (RSS) e CPU del processo del server nel tempo, e la CPU del processo dei client (se satura, le latenze sono gonfiate);
- ogni `--interval` secondi, su file (`load_intervals.py`): latenze dell'intervallo, pulse/GC/salvataggi/reset avvenuti, stato della
  macchina. Il riepilogo si stampa alla fine; `--report file.jsonl` lo rifa' da un file (anche di una prova morta a meta').

Uso:

    uv run python tools/load_test.py --clients 50,100,200 --duration 300 [--db sqlite|postgres] [--json risultati.json]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import resource
import secrets
import signal
import socket
import statistics as st
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import telnetlib3
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_perf import build_world  # noqa: E402  (tools/ non e' un pacchetto)
from load_intervals import Recorder, read_rows, report  # noqa: E402
from load_intervals import percentile as pct  # noqa: E402

RAVNFJORD = ROOT / "definitions" / "zones" / "RavnFjord"
START_ROOM = 400000
DUMMY_VNUM = 400990
PROMPT = re.compile(r"H:-?\d+ M:-?\d+ V:-?\d+> ")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
EXIT = re.compile(r"^\s*(north|south|east|west|up|down):", re.M)
PAGER = "[ENTER or C to continue/Anything else to quit]"
TARGETS = ["fantoccio"] * 6 + ["topo", "gatto", "cane", "ragazzo", "ubriaco", "mendicante"]
WORDS = "ciao salve chi viene a caccia oggi il porto e' pieno di topi vendo una spada buona birra alla taverna".split()
CMD_TIMEOUT = 30.0
CLK_TCK = os.sysconf("SC_CLK_TCK")


def free_port() -> int:
    """Una porta TCP libera su localhost."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def ravnfjord_rooms() -> list[int]:
    """Le stanze di Ravnfjord dove un mob puo' stare (niente `NO_MOB`)."""
    rooms = []
    for f in sorted(RAVNFJORD.glob("rooms*.yaml")):
        rooms += [r["vnum"] for r in yaml.safe_load(f.read_text())["rooms"] if "NO_MOB" not in (r.get("flags") or [])]
    return rooms


def build_extra(base: Path, zones: int, dummies: int) -> list[int]:
    """Il mondo aggiunto: `zones` zone sintetiche stabili (`bench_perf.build_world`) e `dummies` fantocci deboli sparsi per Ravnfjord
    (una cartella che estende la zona 400). Ritorna i vnum delle zone sintetiche."""
    if zones:
        build_world(base, zones, 100, 100, 100, stable=True)
    if dummies:
        d = base / "zones" / "load_dummies"
        d.mkdir(parents=True)
        (d / "zone.yaml").write_text(yaml.safe_dump({"zone_id": "load_dummies", "vnum": 4990, "name": "fantocci", "builder": "load",
                                                     "bottom_vnum": 400000, "top_vnum": 400099, "extends_zone": 400}))
        (d / "mobs.yaml").write_text(yaml.safe_dump({"mobs": [{
            "vnum": DUMMY_VNUM, "keywords": "fantoccio", "short_description": "un fantoccio", "long_description": "Un fantoccio di paglia.",
            "detailed_description": "Un fantoccio per allenarsi.", "level": 1, "thac0": 20, "armor_class": 10, "hp_dice": "1d4+4",
            "damage_dice": "1d2+0", "gold": 1, "experience": 30, "sex": "NEUTRAL", "flags": ["SENTINEL"], "alignment": 0}]}))
        rooms = ravnfjord_rooms()
        per_room: dict[int, int] = defaultdict(int)
        for i in range(dummies):
            per_room[rooms[i % len(rooms)]] += 1
        resets = [{"mob_vnum": DUMMY_VNUM, "max_existing": dummies, "room_vnum": room, "room_limit": n}
                  for room, n in per_room.items() for _ in range(n)]
        (d / "resets.yaml").write_text(yaml.safe_dump({"resets": {"mobs": resets}}))
    return [5000 + z for z in range(zones)]


def write_cfg(tmp: Path, db_url: str, port: int, args: argparse.Namespace) -> Path:
    """La config del server: quella d'esempio (estensioni comprese) con database, porta, livectl e pulse della prova."""
    cfg = yaml.safe_load((ROOT / "pachimud.yaml.example").read_text())
    cfg.update({
        "database_url": db_url, "definition_path": str(ROOT / "definitions"), "host": "127.0.0.1", "port": port,
        "start_room": START_ROOM, "extra_definition_paths": [str(tmp / "extra")], "idle_timeout": 0,
        "pulse_save": max(1, int(args.save_every * 4)),
        "logging": {"level": "WARNING", "file": str(tmp / "server.log")},
        "livectl": {"enabled": True, "socket_path": str(tmp / "live.sock"), "allow_write": True},
        "protocols": {"mccp": False, "mssp": {"enabled": False}},
    })
    for item in args.perf:  # `--perf gc_freeze=true`: chiavi di `performance:` da provare
        key, _, value = item.partition("=")
        cfg.setdefault("performance", {})[key] = yaml.safe_load(value)
    path = tmp / "load.yaml"
    path.write_text(yaml.safe_dump(cfg, allow_unicode=True))
    return path


class Livectl:
    """Client minimo del canale `livectl` (socket Unix, una riga JSON per richiesta)."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader, self.writer, self.n = reader, writer, 0

    @classmethod
    async def connect(cls, path: Path, token: str, timeout: float = 60) -> "Livectl":
        """Si collega (aspettando che il socket esista) e fa l'`hello`."""
        deadline = time.monotonic() + timeout
        while True:
            try:
                live = cls(*await asyncio.open_unix_connection(str(path), limit=2**22))
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                await asyncio.sleep(0.2)
        await live.call("hello", protocols=[1], token=token, client="load_test", actor="load")
        return live

    async def call(self, cmd: str, **params: Any) -> Any:
        """Manda `cmd` e ritorna `result` (oltre le 20 richieste al secondo del canale aspetta e riprova); un errore del server
        diventa `RuntimeError`."""
        while True:
            self.n += 1
            self.writer.write(json.dumps({"id": self.n, "cmd": cmd, "params": params}).encode() + b"\n")
            await self.writer.drain()
            reply = json.loads(await self.reader.readline())
            if reply.get("ok") or reply.get("error", {}).get("code") != "rate_limited":
                break
            await asyncio.sleep(reply["error"].get("params", {}).get("retry_after_ms", 100) / 1000)
        if not reply.get("ok"):
            raise RuntimeError(f"livectl {cmd}: {reply.get('error')}")
        return reply["result"]

    async def timed(self, cmd: str, **params: Any) -> float:
        """Millisecondi di `cmd` (giro completo sul socket: il comando gira nel loop del gioco)."""
        t0 = time.perf_counter()
        await self.call(cmd, **params)
        return (time.perf_counter() - t0) * 1000

    def close(self) -> None:
        """Chiude il canale."""
        self.writer.close()


class Sampler:
    """RSS e CPU di un processo da `/proc` (solo Linux), un campione ogni `every` secondi."""

    def __init__(self, pid: int, every: float = 5.0) -> None:
        self.pid, self.every = pid, every
        self.samples: list[tuple[float, float, float]] = []
        """(secondi dall'inizio, RSS in MB, CPU in % di un core dall'ultimo campione)."""

    def read(self) -> tuple[float, float]:
        """(RSS in MB, secondi di CPU usati finora)."""
        fields = Path(f"/proc/{self.pid}/stat").read_text().rsplit(")", 1)[1].split()
        cpu = (int(fields[11]) + int(fields[12])) / CLK_TCK  # utime + stime
        rss = next(int(line.split()[1]) for line in Path(f"/proc/{self.pid}/status").read_text().splitlines() if line.startswith("VmRSS"))
        return rss / 1024, cpu

    async def run(self) -> None:
        """Campiona finche' non viene cancellato."""
        t0 = time.monotonic()
        _, last_cpu = self.read()
        last = t0
        while True:
            await asyncio.sleep(self.every)
            now = time.monotonic()
            rss, cpu = self.read()
            self.samples.append((now - t0, rss, 100 * (cpu - last_cpu) / (now - last)))
            last, last_cpu = now, cpu

    def summary(self) -> dict[str, float]:
        """RSS iniziale, finale, massimo e pendenza (MB/minuto, retta dei minimi quadrati, tutta e seconda meta'); CPU media e massima."""
        if len(self.samples) < 2:
            return {}
        ts, rss, cpu = zip(*self.samples)
        slope = st.linear_regression(ts, rss).slope * 60
        half = len(ts) // 2  # la seconda meta' distingue una cache che si riempie (piatta) da una perdita (continua a salire)
        late = st.linear_regression(ts[half:], rss[half:]).slope * 60 if len(ts) - half > 1 else slope
        return {"rss_start_mb": round(rss[0], 1), "rss_end_mb": round(rss[-1], 1), "rss_max_mb": round(max(rss), 1),
                "rss_slope_mb_min": round(slope, 2), "rss_slope_2nd_half_mb_min": round(late, 2),
                "cpu_mean_pct": round(st.mean(cpu), 1), "cpu_max_pct": round(max(cpu), 1)}


class Bot:
    """Un giocatore simulato: crea account e personaggio, poi gioca un comando alla volta (aspetta il prompt prima del successivo)."""

    def __init__(self, i: int, rng: random.Random) -> None:
        self.account = f"load{i:04d}"
        self.name = "Bot" + "".join(chr(97 + (i // 26**k) % 26) for k in range(3))
        self.rng = rng
        self.buffer = ""
        self.exits: list[str] = []
        self.reader: Any = None
        self.writer: Any = None

    async def connect(self, port: int) -> None:
        """Si collega a localhost:`port`."""
        self.reader, self.writer = await telnetlib3.open_connection("127.0.0.1", port, encoding="utf8", connect_minwait=0.05,
                                                                    connect_maxwait=0.5)

    def send(self, line: str) -> None:
        """Manda una riga."""
        self.writer.write(line + "\r\n")

    async def read_until(self, match: Any, timeout: float = CMD_TIMEOUT) -> str:
        """Legge finche' `match` (testo o regex) compare; ritorna il testo fino a li' compreso (senza colori) e tiene il resto. Al
        pager risponde `q`."""

        def find() -> int:
            if isinstance(match, str):
                at = self.buffer.find(match)
                return -1 if at < 0 else at + len(match)
            m = match.search(self.buffer)
            return m.end() if m else -1

        async def fill() -> int:
            while (end := find()) < 0:
                data = await self.reader.read(65536)
                if not data:
                    raise ConnectionError(f"{self.name}: connessione chiusa")
                self.buffer = ANSI.sub("", self.buffer + data)
                if PAGER in self.buffer:
                    self.buffer = self.buffer.replace(PAGER, "")
                    self.send("q")
            return end

        end = await asyncio.wait_for(fill(), timeout)
        head, self.buffer = self.buffer[:end], self.buffer[end:]
        return head

    async def idle(self, seconds: float) -> None:
        """Aspetta `seconds` scartando cio' che arriva: i messaggi spontanei hanno il loro prompt, che non deve passare per
        la risposta al comando successivo."""
        try:
            async with asyncio.timeout(seconds):
                while await self.reader.read(65536):
                    pass
        except TimeoutError:
            pass
        self.buffer = ""

    async def say(self, expected: str, line: str) -> None:
        """Aspetta `expected` e risponde `line`."""
        await self.read_until(expected)
        self.send(line)

    async def create(self, port: int) -> float:
        """Account nuovo, lingua inglese, umano guerriero, fino al primo prompt in gioco; ritorna i millisecondi."""
        t0 = time.perf_counter()
        await self.connect(port)
        for expected, line in (("Account name: ", self.account), ("(y/n): ", "y"), ("Choose a password: ", "segreto1"),
                               ("again: ", "segreto1"), ("Choice (< to go back): ", "en"), ("Character name: ", self.name),
                               ("(y/n): ", "y"), ("Choose your race:", "human"), ("Choice (? for help", "human"),
                               ("Choose your sex:", "male"), ("Choice (< to go back): ", "male"), ("Choose your class:", "warrior"),
                               ("Choice (? for help", "warrior"), ("[Press ENTER] ", ""), ("Your choice: ", "1")):
            await self.say(expected, line)
        self.learn(await self.read_until(PROMPT))
        return (time.perf_counter() - t0) * 1000

    def learn(self, text: str) -> None:
        """Le uscite viste nell'ultima descrizione di stanza (se c'e')."""
        if "Exits:" in text:
            self.exits = EXIT.findall(text.rsplit("Exits:", 1)[1])

    def choose(self) -> tuple[str, str]:
        """Il prossimo comando: (tipo, riga), pesati come un giocatore che esplora e combatte."""
        r = self.rng.random()
        if r < 0.30:
            return ("move", self.rng.choice(self.exits)) if self.exits else ("look", "look")
        if r < 0.42:
            return "look", "look"
        if r < 0.52:
            return "say", "say " + " ".join(self.rng.choices(WORDS, k=self.rng.randint(2, 7)))
        if r < 0.67:
            return "info", self.rng.choice(["inventory", "equipment", "score"])
        if r < 0.84:
            return "kill", "kill " + self.rng.choice(TARGETS)
        if r < 0.92:
            return "get", self.rng.choice(["get all", "get all corpse"])
        if r < 0.95:
            return "who", "who"
        return "social", self.rng.choice(["smile", "nod", "grin", "laugh"])

    async def play(self, think: float, stop: asyncio.Event, lat: dict[str, list[float]], measuring: list[bool],
                   errors: list[str], recent: list[float]) -> None:
        """Gioca finche' `stop`: pausa casuale (0.5-1.5 x `think`), comando, attesa del prompt; la latenza va in `lat` solo mentre
        `measuring[0]`, anche in `recent` (l'intervallo in corso)."""
        while not stop.is_set():
            await self.idle(self.rng.uniform(0.5, 1.5) * think)  # combattimento, altri giocatori: non contano
            kind, line = self.choose()
            # shortcut: un messaggio spontaneo (col suo prompt) arrivato fra invio e risposta accorcia la misura; se pesa, scartare fino all'eco
            t0 = time.perf_counter()
            self.send(line)
            try:
                text = await self.read_until(PROMPT)
            except (TimeoutError, asyncio.TimeoutError):
                errors.append(f"timeout {kind}")
                continue
            except ConnectionError as e:
                errors.append(str(e))
                return
            if measuring[0]:
                ms = (time.perf_counter() - t0) * 1000
                lat[kind].append(ms)
                recent.append(ms)
            self.learn(text)

    def close(self) -> None:
        """Chiude la connessione."""
        if self.writer is not None:
            self.writer.close()


def client_cpu() -> float:
    """Secondi di CPU usati finora dal processo dei client."""
    ru = resource.getrusage(resource.RUSAGE_SELF)
    return ru.ru_utime + ru.ru_stime


async def wait_port(port: int, proc: subprocess.Popen[bytes], log: Path, timeout: float = 120) -> None:
    """Aspetta che il server risponda sulla porta (o fallisce col suo log)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError("il server e' uscito: " + log.read_text(errors="replace")[-3000:])
        try:
            _, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.close()
            return
        except OSError:
            await asyncio.sleep(0.2)
    raise TimeoutError("il server non e' partito")


async def run_once(n: int, db_url: str, tmp: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Una prova con `n` client sul database `db_url` (vuoto); ritorna le misure."""
    out: dict[str, Any] = {"clients": n, "db": args.db, "duration_s": args.duration}
    zones = build_extra(tmp / "extra", args.zones, args.dummies)
    port = free_port()
    cfg = write_cfg(tmp, db_url, port, args)
    exe = Path(sys.executable).parent / "pachimud"
    subprocess.run([str(exe), "db", "init", "--cfg-path", str(cfg)], check=True, capture_output=True, cwd=tmp)
    token = secrets.token_hex(32)  # solo per questo server usa-e-getta, mai scritto da nessuna parte
    log = tmp / "server.out"
    with log.open("ab") as fh:
        proc = subprocess.Popen([str(exe), "serve", "--cfg-path", str(cfg)], cwd=tmp, stdout=fh, stderr=subprocess.STDOUT,
                                env={**os.environ, "LIVECTL_TOKEN": token})
    bots: list[Bot] = []
    tasks: list[asyncio.Task[None]] = []
    try:
        await wait_port(port, proc, log)
        live = await Livectl.connect(tmp / "live.sock", token)
        t0 = time.perf_counter()
        for vnum in zones:  # le zone sintetiche si caricano (primo reset) all'avvio, come un mondo grande
            await live.call("zone.reset", zone=vnum)
        out["world_load_s"] = round(time.perf_counter() - t0, 1)

        rng = random.Random(args.seed)
        bots = [Bot(i, random.Random(rng.random())) for i in range(n)]
        gate = asyncio.Semaphore(args.login_concurrency)
        logins: list[float] = []

        async def login(bot: Bot) -> None:
            async with gate:
                logins.append(await bot.create(port))

        t0 = time.perf_counter()
        await asyncio.gather(*(login(b) for b in bots))
        out["login"] = {"total_s": round(time.perf_counter() - t0, 1), "p50_ms": round(pct(logins, 50)), "p95_ms": round(pct(logins, 95)),
                        "max_ms": round(max(logins))}
        print(f"  {n} client in gioco ({out['login']['total_s']} s); riscaldamento {args.warmup} s", flush=True)

        stop, measuring = asyncio.Event(), [False]
        lat: dict[str, list[float]] = defaultdict(list)
        errors: list[str] = []
        sampler = Sampler(proc.pid)
        rec = Recorder(args.intervals, args.interval, n, args.db, sampler.read)
        tasks = [asyncio.create_task(b.play(args.think, stop, lat, measuring, errors, rec.latencies)) for b in bots]
        await asyncio.sleep(args.warmup)

        await live.call("perf.stats", reset=True)
        sampling = asyncio.create_task(sampler.run())
        if args.interval:
            rec.start()
        measuring[0] = True
        cpu0, wall0 = client_cpu(), time.monotonic()
        ravn_resets: list[float] = []
        end = time.monotonic() + args.duration
        next_reset = time.monotonic() + args.reset_every
        while (now := time.monotonic()) < end:  # un solo giro per reset e intervalli: il canale livectl fa una richiesta alla volta
            await asyncio.sleep(max(0.0, min(next_reset, rec.next, end) - now))
            if next_reset <= time.monotonic() < end:
                rec.reset_ms = await live.timed("zone.reset", zone=400)  # ripopola i fantocci e misura il reset con N giocatori
                ravn_resets.append(rec.reset_ms)
                next_reset = time.monotonic() + args.reset_every
            if time.monotonic() >= rec.next:
                rec.sample(await live.call("perf.stats"), len(errors))
        if args.interval and time.monotonic() - rec.last >= 1:  # l'ultimo intervallo, piu' corto
            rec.sample(await live.call("perf.stats"), len(errors))
        measuring[0] = False
        out["client_cpu_pct"] = round(100 * (client_cpu() - cpu0) / (time.monotonic() - wall0), 1)
        stats = await live.call("perf.stats")
        sampling.cancel()
        out["timings"] = stats["timings"]
        out["world"] = {"zones": len(zones) + 1, **stats["world"]}
        out["process"] = sampler.summary()
        every = [x for xs in lat.values() for x in xs]
        out["latency"] = {"commands": len(every), "per_s": round(len(every) / args.duration, 1), "p50_ms": round(pct(every, 50), 1),
                          "p95_ms": round(pct(every, 95), 1), "p99_ms": round(pct(every, 99), 1), "max_ms": round(max(every, default=0), 1),
                          "by_kind": {k: {"n": len(v), "p50_ms": round(pct(v, 50), 1), "p95_ms": round(pct(v, 95), 1)} for k, v in sorted(lat.items())}}
        out["errors"] = {"count": len(errors), "first": errors[:5]}

        stop.set()
        await asyncio.gather(*tasks, return_exceptions=True)
        bench = [await live.timed("zone.reset", zone=v) for v in zones[:10]]
        out["zone_reset_ms"] = {"ravnfjord_mean": round(st.mean(ravn_resets), 1) if ravn_resets else None,
                                "ravnfjord_max": round(max(ravn_resets), 1) if ravn_resets else None,
                                "bench_mean": round(st.mean(bench), 1) if bench else None, "bench_max": round(max(bench), 1) if bench else None}
        live.close()

        t0 = time.monotonic()  # arresto con tutti collegati: salva tutti i personaggi
        proc.send_signal(signal.SIGTERM)
        while proc.poll() is None and time.monotonic() - t0 < 120:
            await asyncio.sleep(0.05)
        out["shutdown_s"] = round(time.monotonic() - t0, 2)
        out["shutdown_code"] = proc.returncode
        text = log.read_text(errors="replace") + ((tmp / "server.log").read_text(errors="replace") if (tmp / "server.log").exists() else "")
        out["server_tracebacks"] = text.count("Traceback")
        at = text.find("Traceback")
        logged_by = text.rfind("\n", 0, text.rfind("\n", 0, at)) + 1  # la riga di log che ha registrato l'eccezione
        out["server_traceback_first"] = text[logged_by:at + 3000] if at >= 0 else ""
    except Exception:
        for f in (log, tmp / "server.log"):
            if f.exists():
                print(f"ultime righe di {f.name}:\n" + f.read_text(errors="replace")[-3000:], file=sys.stderr, flush=True)
        raise
    finally:
        for t in tasks:
            t.cancel()
        for b in bots:
            b.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    return out


def pg_create(base: str, name: str) -> str:
    """Crea il database usa-e-getta `name` (deve cominciare con `pachimud_ci`) e ne ritorna l'URL."""
    assert name.startswith("pachimud_ci"), "solo database usa-e-getta pachimud_ci*"
    host = re.sub(r"^.*@", "", base).split("/")[0].split(":")[0] or "localhost"
    subprocess.run(["createdb", "-h", host, name], check=True)
    return f"{base.rstrip('/')}/{name}"


def pg_drop(base: str, name: str) -> None:
    """Cancella il database usa-e-getta `name`."""
    assert name.startswith("pachimud_ci")
    host = re.sub(r"^.*@", "", base).split("/")[0].split(":")[0] or "localhost"
    subprocess.run(["dropdb", "-h", host, "--if-exists", "--force", name], check=False)


def print_run(r: dict[str, Any]) -> None:
    """Stampa le misure principali di una prova."""
    t = r["timings"]
    row = lambda k: t.get(k, {})  # noqa: E731
    print(f"== {r['clients']} client, {r['db']}, {r['duration_s']} s ==")
    print(f"  login: {r['login']}  mondo: {r['world']} (caricato in {r['world_load_s']} s)")
    for k in ("lag", "pulse", "violence", "mobiles", "tick_characters", "update_zones", "gmcp", "flow", "mud_hour", "save_round", "gc"):
        s = row(k)
        if s:
            print(f"  {k:16} n={s['count']:6} media {s['mean_ms']:8.2f}  p95 {s['p95_ms']:8.2f}  max {s['max_ms']:8.2f}  >budget {s['over_budget']}")
    lat = r["latency"]
    print(f"  latenza: {lat['commands']} comandi ({lat['per_s']}/s) p50 {lat['p50_ms']} p95 {lat['p95_ms']} p99 {lat['p99_ms']} "
          f"max {lat['max_ms']} ms; per tipo {json.dumps(lat['by_kind'])}")
    print(f"  reset zone (ms): {r['zone_reset_ms']}  arresto (salva tutti): {r['shutdown_s']} s, codice {r['shutdown_code']}")
    print(f"  processo: {r['process']}  CPU dei client: {r['client_cpu_pct']}%  errori: {r['errors']}  traceback: {r['server_tracebacks']}")
    if r.get("server_traceback_first"):
        print("  primo traceback del server:\n" + r["server_traceback_first"])


async def main() -> None:
    """Legge le opzioni ed esegue una prova per ogni numero di client."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--clients", default="50,100,200", help="numeri di client separati da virgole (una prova ciascuno)")
    ap.add_argument("--duration", type=float, default=300, help="secondi di misura (dopo il riscaldamento)")
    ap.add_argument("--warmup", type=float, default=30, help="secondi di gioco prima della misura")
    ap.add_argument("--think", type=float, default=1.0, help="secondi medi fra due comandi di un client")
    ap.add_argument("--db", choices=["sqlite", "postgres"], default="sqlite")
    ap.add_argument("--pg-base", default=f"postgresql+asyncpg://{os.environ.get('USER', 'postgres')}@localhost",
                    help="URL del server PostgreSQL senza database (la password in ~/.pgpass o PGPASSWORD)")
    ap.add_argument("--zones", type=int, default=60, help="zone sintetiche da 100 stanze, 100 mob e 100 oggetti")
    ap.add_argument("--dummies", type=int, default=150, help="fantocci da combattimento in Ravnfjord")
    ap.add_argument("--save-every", type=float, default=60, help="secondi fra due salvataggi periodici (pulse_save)")
    ap.add_argument("--reset-every", type=float, default=60, help="secondi fra due reset di Ravnfjord via livectl")
    ap.add_argument("--login-concurrency", type=int, default=20)
    ap.add_argument("--perf", action="append", default=[], metavar="CHIAVE=VALORE",
                    help="una chiave di `performance:` da impostare (ripetibile), es. `--perf gc_freeze=true --perf gc_threshold=[50000,20,20]`")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--json", type=Path, help="scrive qui tutte le misure")
    ap.add_argument("--interval", type=float, default=10, help="secondi per riga delle misure nel tempo (0 = spente)")
    ap.add_argument("--report", type=Path, metavar="FILE.jsonl", help="non fa nessuna prova: stampa il riepilogo di un file di intervalli")
    ap.add_argument("--workdir", type=Path, help="dove creare la cartella temporanea (SQLite, log, config): di serie quella di sistema, "
                    "spesso in RAM (tmpfs); per misurare SQLite su disco indicane una su disco")
    args = ap.parse_args()
    if args.report:
        print(report(read_rows(args.report)))
        return
    stamp = time.strftime("%Y%m%d-%H%M%S")
    args.intervals = (args.json.with_suffix(".intervalli.jsonl") if args.json
                      else (args.workdir or Path.cwd()) / f"load-{stamp}.intervalli.jsonl").resolve()
    if args.interval:
        args.intervals.write_text("")
        print(f"misure nel tempo, una riga ogni {args.interval:g} s: {args.intervals}", flush=True)
    results = []
    for n in (int(x) for x in args.clients.split(",")):
        hard = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
        resource.setrlimit(resource.RLIMIT_NOFILE, (min(hard, max(4096, n * 4)), hard))
        with tempfile.TemporaryDirectory(prefix="pachimud_load_", dir=args.workdir) as tmp:
            name = f"pachimud_ci_load_{os.getpid()}_{n}"
            db_url = pg_create(args.pg_base, name) if args.db == "postgres" else f"sqlite+aiosqlite:///{tmp}/load.db"
            try:
                r = await run_once(n, db_url, Path(tmp), args)
            finally:
                if args.db == "postgres":
                    pg_drop(args.pg_base, name)
        print_run(r)
        results.append(r)
        if args.interval:
            print(report([row for row in read_rows(args.intervals) if row["clients"] == n]), flush=True)
        if args.json:
            args.json.write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
