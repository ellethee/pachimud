"""MCCP: il server offre solo MCCP2. MCCP3 di telnetlib3 5.0.2 perde quello che il client scrive (docs/sicurezza.md, «MCCP2»)."""

import asyncio
import zlib

import telnetlib3
from telnetlib3.telopt import DO, IAC, MCCP2_COMPRESS, MCCP3_COMPRESS, SB, SE, TTYPE, WILL

from pachimud.server.protocols import TelnetServerMccp2

from .harness import Client


async def _serve(shell) -> tuple[telnetlib3.Server, int]:
    """Il server telnet di `run_server` (MCCP acceso) con la shell `shell` su una porta libera; ritorna anche la porta."""
    server = await telnetlib3.create_server("127.0.0.1", 0, shell=shell, compression=True, protocol_factory=TelnetServerMccp2,
                                            connect_maxwait=0.3)
    assert server.sockets
    return server, server.sockets[0].getsockname()[1]


async def test_a_client_that_compresses_right_after_mccp3_start_is_not_lost() -> None:
    """Un client MCCP3 come da specifica comprime subito dopo `IAC SB MCCP3 IAC SE`, anche nello stesso pacchetto: il server di
    telnetlib3 attiva la decompressione solo a fine pacchetto, legge in chiaro i byte compressi e chiude con `MCCP3 decompression
    error` (col server vero e il client di telnetlib3 succedeva in una connessione su due). Il server non offre MCCP3: il client
    scrive in chiaro e la riga arriva; MCCP2 resta offerto."""
    lines: list[str] = []

    async def shell(reader, writer) -> None:
        writer.write("nome: ")
        lines.append(await reader.readline())
        writer.write("ok\r\n")
        await writer.drain()
        writer.close()

    server, port = await _serve(shell)
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        seen, answered, sent = b"", False, False
        while b"ok" not in seen:
            seen += await asyncio.wait_for(reader.read(4096), 5)
            if not answered and IAC + DO + TTYPE in seen:
                writer.write(IAC + WILL + TTYPE)  # un si' qualunque: il server passa alle opzioni avanzate (MCCP)
                answered = True
            if not sent and IAC + WILL + MCCP3_COMPRESS in seen:  # la riga compressa nello stesso pacchetto dell'inizio di MCCP3
                zipper = zlib.compressobj()
                writer.write(IAC + DO + MCCP3_COMPRESS + IAC + SB + MCCP3_COMPRESS + IAC + SE
                             + zipper.compress(b"pippo\r\n") + zipper.flush(zlib.Z_SYNC_FLUSH))
                sent = True
            elif not sent and b"nome: " in seen:
                writer.write(b"pippo\r\n")
                sent = True
        writer.close()
    finally:
        server.close()
    assert lines == ["pippo\r\n"]
    assert IAC + WILL + MCCP2_COMPRESS in seen and IAC + WILL + MCCP3_COMPRESS not in seen


async def test_the_telnetlib3_client_still_gets_mccp2() -> None:
    """Il client di telnetlib3 (compressione accettata se offerta) riceve l'output compresso con MCCP2 e il dialogo funziona."""

    async def shell(reader, writer) -> None:
        writer.write("nome: ")
        writer.write(f"letto {(await reader.readline()).strip()}\r\n")
        await writer.drain()
        writer.close()

    server, port = await _serve(shell)
    try:
        c = await Client.connect(port)
        await c.say("nome: ", "pippo")
        await c.expect("letto pippo")
        assert c.writer.mccp2_active and not c.writer.mccp3_active
        c.close()
    finally:
        server.close()
