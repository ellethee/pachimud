"""Client telnet persistente per far giocare un agente (o una persona da riga di comando) su un server PachiMud di prova.

Un agente che puo' solo lanciare comandi di shell non puo' tenere aperta una connessione telnet fra una chiamata e l'altra. Questo script
la tiene lui: `start` avvia in background un processo che si collega al gioco, scrive tutto in un registro (`<cartella>/<nome>.log`) e
ascolta su un socket Unix (`<cartella>/<nome>.sock`); `send`, `read` e `stop` parlano con quel processo.

    uv run python tools/mud_session.py start  ann --port 6001 --dir /tmp/prova
    uv run python tools/mud_session.py send   ann "look" "inventory" --dir /tmp/prova      # stampa la risposta
    uv run python tools/mud_session.py read   ann --dir /tmp/prova                          # cio' che e' arrivato da solo (tell, gruppo...)
    uv run python tools/mud_session.py stop   ann --dir /tmp/prova                          # chiude la connessione (NON e' `quit` nel gioco)

Il testo che stampa non ha i codici colore ANSI. Il registro ha una riga per cio' che e' stato mandato (`>>`) e per cio' che e' arrivato
(`<<`), con data e ora: e' la fonte del diario (`docs/test-agenti.md`). Per uscire dal gioco in modo pulito mandare `quit` (o `rent`
dal receptionist) prima di `stop`. Solo server di prova: niente password vere."""

import argparse
import asyncio
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import telnetlib3

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Za-z0-9]")
"""I codici di controllo ANSI (colori, cursore) da togliere dal testo."""
DEFAULT_WAIT = 1.2
"""Secondi di silenzio dopo i quali si considera finita la risposta del gioco."""
DEFAULT_MAX = 10.0
"""Secondi massimi che `send` aspetta la risposta (un combattimento lungo continua a scrivere: si legge col `read` successivo)."""


def clean(text: str) -> str:
    """Il testo senza codici ANSI e senza `\\r`."""
    return ANSI.sub("", text).replace("\r", "")


class Session:
    """La connessione al gioco, il registro e il testo non ancora consegnato a `send`/`read`."""

    def __init__(self, name: str, directory: Path) -> None:
        self.name, self.directory = name, directory
        self.log = (directory / f"{name}.log").open("a", encoding="utf-8", buffering=1)
        self.pending: list[str] = []
        self.echo: str | None = None
        """L'ultima riga mandata, finche' il server non ne ha rimandato l'eco (non e' testo del gioco)."""
        self.held = ""
        """La parte di eco arrivata finora."""
        self.tail = ""
        """Gli ultimi caratteri ricevuti: se chiedono una password, la riga dopo non va nel registro."""
        self.last_data = time.monotonic()
        self.closed = False
        self.lock = asyncio.Lock()
        self.reader: Any = None
        self.writer: Any = None

    def write_log(self, mark: str, text: str) -> None:
        """Una riga di registro per ogni riga di testo, con l'ora."""
        stamp = datetime.now().isoformat(timespec="seconds")
        for line in text.split("\n"):
            if line.strip():
                self.log.write(f"{stamp} {mark} {line}\n")

    async def connect(self, host: str, port: int) -> None:
        """Si collega al gioco e fa partire la lettura continua."""
        self.reader, self.writer = await telnetlib3.open_connection(host, port, encoding="utf8", connect_minwait=0.2, connect_maxwait=1.0)
        self.write_log("##", f"collegato a {host}:{port}")
        asyncio.create_task(self.pump())

    async def pump(self) -> None:
        """Legge senza fermarsi cio' che arriva dal gioco (anche i messaggi non richiesti) e lo mette da parte."""
        try:
            while data := await self.reader.read(4096):
                self.last_data = time.monotonic()
                if text := self.drop_echo(clean(data)):
                    self.pending.append(text)
                    self.tail = (self.tail + text)[-200:]
                    self.write_log("<<", text)
        except (ConnectionError, OSError):
            pass
        self.closed = True
        self.write_log("##", "connessione chiusa dal gioco")

    def drop_echo(self, text: str) -> str:
        """Toglie dal testo ricevuto l'eco della riga mandata (il server rimanda i caratteri digitati, anche a pezzi); se il server non fa
        eco, cio' che e' stato trattenuto torna com'era."""
        if self.echo is None:
            return text
        candidate = self.held + text
        if self.echo.startswith(candidate):  # eco ancora incompleta: si aspetta il resto
            self.held = candidate
            return ""
        line, self.echo, self.held = self.echo, None, ""
        return candidate[len(line):] if candidate.startswith(line) else candidate

    async def take(self, wait: float, limit: float) -> str:
        """Aspetta `wait` secondi di silenzio (al massimo `limit`) e ritorna il testo arrivato da quando e' stato consegnato l'ultima volta."""
        start = time.monotonic()
        while not self.closed and time.monotonic() - self.last_data < wait and time.monotonic() - start < limit:
            await asyncio.sleep(0.05)
        if self.held:  # l'eco non e' arrivata intera: non era eco
            self.pending.append(self.held)
            self.held, self.echo = "", None
        text, self.pending = "".join(self.pending), []
        return text

    async def handle(self, request: dict[str, Any]) -> dict[str, Any]:
        """Un comando del client: `send` (manda righe e ritorna la risposta), `read` (solo cio' che e' arrivato) o `stop`."""
        op, wait, limit = request.get("op"), float(request.get("wait", DEFAULT_WAIT)), float(request.get("max", DEFAULT_MAX))
        async with self.lock:
            if op == "send":
                if self.closed:
                    return {"text": await self.take(0, 0), "closed": True}
                self.pending.clear() if request.get("fresh") else None
                for line in request.get("lines", []):
                    secret = "password" in self.tail.lower().rsplit("\n", 1)[-1]  # la riga dopo la domanda di una password non si registra
                    self.write_log(">>", "********" if secret else line)
                    self.echo, self.held = (None if secret else line), ""
                    self.writer.write(line + "\r\n")
                    await asyncio.sleep(0.05)
                self.last_data = time.monotonic()
                return {"text": await self.take(wait, limit), "closed": self.closed}
            if op == "read":
                return {"text": await self.take(wait, limit), "closed": self.closed}
            if op == "stop":
                self.write_log("##", "chiuso da mud_session stop")
                self.writer.close()
                self.closed = True
                return {"text": await self.take(0, 0), "closed": True}
        return {"error": f"operazione sconosciuta: {op}"}


async def serve(name: str, directory: Path, host: str, port: int) -> None:
    """Il processo in background: si collega e risponde ai client sul socket Unix finche' non riceve `stop` o il gioco chiude."""
    session = Session(name, directory)
    await session.connect(host, port)
    done = asyncio.Event()

    async def client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            reply = await session.handle(json.loads(await reader.readline()))
        except Exception as exc:  # una richiesta storta non ferma la sessione
            reply = {"error": f"{type(exc).__name__}: {exc}"}
        writer.write(json.dumps(reply).encode() + b"\n")
        await writer.drain()
        writer.close()
        if session.closed:
            await asyncio.sleep(0.5)
            done.set()

    sock = directory / f"{name}.sock"
    sock.unlink(missing_ok=True)
    server = await asyncio.start_unix_server(client, path=str(sock))
    async with server:
        await done.wait()
    sock.unlink(missing_ok=True)


def call(name: str, directory: Path, request: dict[str, Any]) -> dict[str, Any]:
    """Manda `request` al processo di `name` e ritorna la risposta; `SystemExit` con un messaggio se non c'e'."""

    async def go() -> dict[str, Any]:
        reader, writer = await asyncio.open_unix_connection(str(directory / f"{name}.sock"))
        writer.write(json.dumps(request).encode() + b"\n")
        await writer.drain()
        reply = json.loads(await reader.readline())
        writer.close()
        return reply

    try:
        return asyncio.run(go())
    except (FileNotFoundError, ConnectionRefusedError):
        raise SystemExit(f"nessuna sessione '{name}' in {directory}: la connessione e' chiusa o non e' mai stata aperta (`start`)") from None


def start(name: str, directory: Path, host: str, port: int) -> None:
    """Lancia il processo in background e aspetta che il socket ci sia."""
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / f"{name}.sock").exists():
        raise SystemExit(f"la sessione '{name}' esiste gia' in {directory} (`stop` prima, o un altro nome)")
    subprocess.Popen([sys.executable, __file__, "daemon", name, "--dir", str(directory), "--host", host, "--port", str(port)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=(directory / f"{name}.err").open("a"), start_new_session=True)
    for _ in range(100):
        if (directory / f"{name}.sock").exists():
            return
        time.sleep(0.1)
    raise SystemExit(f"la sessione '{name}' non si e' avviata (vedi {directory / (name + '.err')}): il server e' acceso su {host}:{port}?")


def main() -> None:
    """Riga di comando."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("op", choices=["start", "send", "read", "stop", "daemon"])
    parser.add_argument("name", help="nome della sessione (di solito quello del personaggio)")
    parser.add_argument("lines", nargs="*", help="`send`: le righe da mandare al gioco, una per argomento")
    parser.add_argument("--dir", default="mud-session", help="cartella dei registri e dei socket (default: ./mud-session)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=6001)
    parser.add_argument("--wait", type=float, default=DEFAULT_WAIT, help="secondi di silenzio che chiudono la risposta")
    parser.add_argument("--max", type=float, default=DEFAULT_MAX, help="secondi massimi di attesa della risposta")
    parser.add_argument("--fresh", action="store_true", help="`send`: scarta prima cio' che era arrivato e non ancora letto")
    args = parser.parse_args()
    directory = Path(args.dir)
    if args.op == "daemon":
        asyncio.run(serve(args.name, directory, args.host, args.port))
    elif args.op == "start":
        start(args.name, directory, args.host, args.port)
        print(f"sessione '{args.name}' avviata; registro: {directory / (args.name + '.log')}")
    else:
        reply = call(args.name, directory, {"op": args.op, "lines": args.lines, "wait": args.wait, "max": args.max, "fresh": args.fresh})
        if "error" in reply:
            raise SystemExit(reply["error"])
        print(reply["text"].rstrip("\n"))
        if reply["closed"]:
            print("[connessione chiusa]")


if __name__ == "__main__":
    main()
