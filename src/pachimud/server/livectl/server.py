"""Server `livectl` v1 (socket Unix) nello stesso processo asyncio del gioco."""

import asyncio
import inspect
import hmac
import json
import os
import socket
import struct
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime
from logging import getLogger
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .commands import WRITE, Commands
from .protocol import Err, check_keys, get_int, parse_request

if TYPE_CHECKING:
    from pachimud.server.pachimud_server import PachimudServer

log = getLogger(__name__)

MAX_LINE = 4096
MAX_RESPONSE = 65536
HELLO_TIMEOUT = 5.0
IDLE_TIMEOUT = 300.0
RATE_PER_SEC = 20
MIN_TOKEN = 32
LIMITS = {
    "max_line": MAX_LINE, "max_response": MAX_RESPONSE, "max_pending": 8,
    "request_timeout_ms": 2000, "max_text": 400,
}  # fmt: skip


class LivectlServer:
    """Canale di controllo per l'editor: `await start()` all'avvio, `await stop()` alla chiusura."""

    def __init__(self, srv: "PachimudServer", get_pulse: Callable[[], int] = lambda: 0) -> None:
        self.srv = srv
        self.cfg = srv.cfg.livectl
        self.commands = Commands(srv, get_pulse)
        self.token = ""
        self.server: asyncio.Server | None = None
        self.connections = 0
        self.conn_seq = 0
        self.hello_failures: deque[float] = deque()
        self.audit_ok = True
        self.writers: set[asyncio.StreamWriter] = set()

    async def start(self) -> bool:
        """Avvia il canale; ritorna False (e logga) se non puo' partire. Il gioco parte comunque."""
        token = os.environ.pop("LIVECTL_TOKEN", "")
        if len(token) < MIN_TOKEN:
            log.warning("livectl non attivo: LIVECTL_TOKEN assente o piu' corto di %d caratteri", MIN_TOKEN)
            return False
        path = Path(self.cfg.socket_path)
        if not path.is_absolute():
            log.warning("livectl non attivo: socket_path deve essere assoluto")
            return False
        if path.exists():
            try:
                _, w = await asyncio.open_unix_connection(str(path))
                w.close()
                log.warning("livectl non attivo: %s risponde gia' (altra istanza?)", path)
                return False
            except OSError:
                path.unlink(missing_ok=True)
        self.token = token
        self.audit_path = Path(self.cfg.audit_path) if self.cfg.audit_path else path.parent / "livectl.audit"
        old = os.umask(0o177)
        try:
            self.server = await asyncio.start_unix_server(
                self._handle, path=str(path), limit=MAX_LINE + 2
            )
        finally:
            os.umask(old)
        self.path = path
        log.info("livectl in ascolto su %s (write=%s)", path, self.cfg.allow_write)
        return True

    async def stop(self) -> None:
        """Chiude il canale e rimuove il socket."""
        if self.server:
            self.server.close()
            for w in list(self.writers):
                w.close()
            await self.server.wait_closed()
            self.path.unlink(missing_ok=True)

    # ---- connessione ----

    async def _send(self, writer: asyncio.StreamWriter, rid: Any, result: Any = None, err: Err | None = None) -> None:
        if err:
            body: dict[str, Any] = {"code": err.code, "message": err.message}
            if err.params:
                body["params"] = err.params
            msg = {"id": rid, "ok": False, "error": body}
        else:
            msg = {"id": rid, "ok": True, "result": result}
        data = json.dumps(msg, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
        if len(data) > MAX_RESPONSE:
            data = json.dumps({"id": rid, "ok": False, "error": {"code": "internal", "message": "risposta troppo grande"}}).encode() + b"\n"
        writer.write(data)
        await writer.drain()

    def _peer_uid(self, writer: asyncio.StreamWriter) -> int:
        sock = writer.get_extra_info("socket")
        pid, uid, _gid = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
        return uid

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.conn_seq += 1
        self.writers.add(writer)
        st: dict[str, Any] = {"conn": self.conn_seq, "authed": False, "fails": 0, "actor": "-", "bucket": float(RATE_PER_SEC), "t": time.monotonic()}
        try:
            uid = self._peer_uid(writer)
            if uid != os.getuid():
                return
            st["uid"] = uid
            if self.connections >= self.cfg.max_connections:
                await self._send(writer, None, err=Err("too_many_connections"))
                return
            self.connections += 1
            try:
                await self._loop(reader, writer, st)
            finally:
                self.connections -= 1
        except (ConnectionError, asyncio.IncompleteReadError, OSError):
            pass
        except Exception:
            log.exception("livectl: errore nella connessione")
        finally:
            self.writers.discard(writer)
            writer.close()

    async def _loop(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, st: dict[str, Any]) -> None:
        while True:
            timeout = IDLE_TIMEOUT if st["authed"] else HELLO_TIMEOUT
            try:
                raw = await asyncio.wait_for(reader.readuntil(b"\n"), timeout)
            except (asyncio.TimeoutError, asyncio.IncompleteReadError):
                return
            except (asyncio.LimitOverrunError, ValueError):
                await self._send(writer, None, err=Err("line_too_long"))
                return
            rid: Any = None
            try:
                rid, cmd, params = parse_request(raw.rstrip(b"\r\n"))
                self._rate(st)
                result = await self._run(cmd, params, st)
                await self._send(writer, rid, result)
            except Err as e:
                self._audit(st, "-", "error", f"code={e.code}")
                await self._send(writer, rid, err=e)
                if e.code == "bad_json" or (e.code == "auth_failed" and st["fails"] >= 3):
                    return
            except Exception:
                log.exception("livectl: errore interno")
                await self._send(writer, rid, err=Err("internal", "errore interno"))

    def _rate(self, st: dict[str, Any]) -> None:
        now = time.monotonic()
        st["bucket"] = min(RATE_PER_SEC, st["bucket"] + (now - st["t"]) * RATE_PER_SEC)
        st["t"] = now
        if st["bucket"] < 1:
            raise Err("rate_limited", "troppe richieste", retry_after_ms=100)
        st["bucket"] -= 1

    async def _run(self, cmd: str, params: dict[str, Any], st: dict[str, Any]) -> Any:
        if cmd == "hello":
            return self._hello(params, st)
        if not st["authed"]:
            raise Err("auth_required", "serve hello")
        entry = self.commands.table.get(cmd)
        if entry is None:
            raise Err("unknown_command", "comando sconosciuto")
        klass, fn, _ = entry
        if klass == WRITE and not self.cfg.allow_write:
            raise Err("command_disabled", "classe write disattivata")
        if klass == WRITE and not self.audit_ok:
            raise Err("unavailable", "audit non scrivibile")
        try:
            result = fn(params)
            if inspect.isawaitable(result):
                result = await result
        except Err as e:
            self._audit(st, cmd, "error", f"code={e.code}", klass)
            raise
        self._audit(st, cmd, "ok", "", klass)
        return result

    def _hello(self, p: dict[str, Any], st: dict[str, Any]) -> Any:
        now = time.monotonic()
        while self.hello_failures and now - self.hello_failures[0] > 60:
            self.hello_failures.popleft()
        if len(self.hello_failures) > 10:
            raise Err("rate_limited", "troppi hello falliti", retry_after_ms=30000)
        check_keys(p, required=("protocols", "token"), optional=("client", "actor"))
        protocols = p["protocols"]
        if not isinstance(protocols, list) or not all(isinstance(x, int) for x in protocols):
            raise Err("bad_params", "protocols non valido", field="protocols")
        token = p["token"]
        if not isinstance(token, str) or not hmac.compare_digest(token.encode(), self.token.encode()):
            st["fails"] += 1
            self.hello_failures.append(now)
            raise Err("auth_failed", "autenticazione fallita")
        if 1 not in protocols:
            raise Err("protocol_unsupported", "protocollo non supportato", supported=[1])
        st["authed"] = True
        st["actor"] = "".join(c for c in str(p.get("actor", "-"))[:64] if c.isprintable() and c != " ") or "-"
        return {
            "protocol": 1,
            "mud": {"kind": "pachimud", "name": self.srv.cfg.server_name, "version": self.srv.version, "module": "livectl 0.1"},
            "limits": LIMITS,
            "features": ["content.validate", "board.list", *(["content.reload", "board.delete", "board.clear"] if self.cfg.allow_write else [])],
            "commands": self.commands.describe(self.cfg.allow_write),
        }

    def _audit(self, st: dict[str, Any], cmd: str, result: str, extra: str, klass: str = "read") -> None:
        """Riga di audit (append-only) per le scritture; mai token o testi liberi."""
        if klass != WRITE and result == "ok":
            return
        line = f"{datetime.now().astimezone().strftime('%Y-%m-%dT%H:%M:%S%z')} conn={st['conn']} uid={st.get('uid')} actor={st['actor']} cmd={cmd} result={result} {extra}".rstrip()
        try:
            with open(self.audit_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
            self.audit_ok = True
        except OSError:
            self.audit_ok = False
        log.info("livectl %s", line)
