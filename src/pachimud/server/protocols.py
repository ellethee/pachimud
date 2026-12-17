"""MSSP (MUD Server Status Protocol): i dati che i siti di elenco dei MUD chiedono al server, offerti a chi lo negozia; il server telnet
che offre solo MCCP2 (`TelnetServerMccp2`)."""

import asyncio
import ipaddress
import struct
from logging import getLogger
from typing import TYPE_CHECKING, Any

from telnetlib3.server import TelnetServer
from telnetlib3.stream_writer import TelnetWriterUnicode as WriterType
from telnetlib3.telopt import MCCP3_COMPRESS, MSSP, WILL

if TYPE_CHECKING:
    from pachimud.server.pachimud_server import PachimudServer

log = getLogger(__name__)

LANGUAGE_NAMES = {"it": "Italian", "en": "English"}
"""Nome inglese (quello che vuole MSSP) delle lingue di serie, per `LANGUAGE` quando `protocols.mssp.language` e' vuoto."""


class _WriterNoMccp3(WriterType):
    """Il writer di telnetlib3 che non offre `WILL MCCP3`: a un `DO MCCP3` non chiesto telnetlib3 risponde gia' `WONT`."""

    def iac(self, cmd: bytes, opt: bytes = b"") -> bool:
        """Come `TelnetWriter.iac`, ma `WILL MCCP3` non parte."""
        return False if (cmd, opt) == (WILL, MCCP3_COMPRESS) else super().iac(cmd, opt)


class TelnetServerMccp2(TelnetServer):
    """Il server di telnetlib3 con `compression=True` offre MCCP2 e MCCP3; questo solo MCCP2. MCCP3 di telnetlib3 5.0.2 perde dati: il
    server attiva la decompressione solo a fine pacchetto (i byte compressi che arrivano insieme a `IAC SB MCCP3 IAC SE` li legge in
    chiaro, poi `MCCP3 decompression error`) e il suo client manda in chiaro le risposte che seguono `SB MCCP3` nello stesso pacchetto.
    MCCP3 comprime solo quello che scrive il giocatore, poco: senza non si perde nulla (docs/sicurezza.md, «MCCP2»)."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(writer_factory_encoding=_WriterNoMccp3, **kwargs)


V2_SIGNATURE = b"\r\n\r\n\x00\r\nQUIT\n"
"""Inizio dell'intestazione del protocollo PROXY v2."""
MAX_V1 = 107
"""Lunghezza massima di una riga PROXY v1 (specifica HAProxy)."""


def parse_proxy_header(data: bytes) -> tuple[str, tuple[str, int] | None, int]:
    """Legge l'intestazione del protocollo PROXY (v1 testo o v2 binario) all'inizio di `data`: `("ok", (ip, porta) o None, byte usati)`
    (`None` per `LOCAL`/`UNKNOWN`: nessun indirizzo), `("more", None, 0)` se manca ancora qualcosa, `("bad", None, 0)` se non e' PROXY."""
    return _parse_proxy_v1(data) if data.startswith(b"PROXY ") else _parse_proxy_v2(data)


def _parse_proxy_v1(data: bytes) -> tuple[str, tuple[str, int] | None, int]:
    """L'intestazione v1 (una riga di testo che inizia per `PROXY `); ritorna come `parse_proxy_header`."""
    end = data.find(b"\r\n", 0, MAX_V1)
    if end < 0:
        return ("more", None, 0) if len(data) < MAX_V1 else ("bad", None, 0)
    parts = data[:end].decode("ascii", "replace").split(" ")
    if len(parts) >= 6 and parts[1] in ("TCP4", "TCP6") and parts[5].isdigit():
        try:
            return "ok", (str(ipaddress.ip_address(parts[2])), int(parts[4])), end + 2
        except ValueError:
            return "bad", None, 0
    return ("ok", None, end + 2) if parts[1:2] == ["UNKNOWN"] else ("bad", None, 0)


def _parse_proxy_v2(data: bytes) -> tuple[str, tuple[str, int] | None, int]:
    """L'intestazione v2 (binaria, inizia per `V2_SIGNATURE`); ritorna come `parse_proxy_header`."""
    if len(data) < 16 and (V2_SIGNATURE.startswith(data[:12]) or b"PROXY ".startswith(data)):
        return "more", None, 0
    if data[:12] != V2_SIGNATURE:
        return "bad", None, 0
    ver_cmd, fam, length = data[12], data[13], struct.unpack("!H", data[14:16])[0]
    if len(data) < 16 + length:
        return "more", None, 0
    body, used = data[16 : 16 + length], 16 + length
    if ver_cmd >> 4 != 2 or ver_cmd & 0xF not in (0, 1):
        return "bad", None, 0
    if ver_cmd & 0xF == 0:  # LOCAL: controllo di salute del proxy
        return "ok", None, used
    if fam >> 4 == 1 and len(body) >= 12:
        return "ok", (str(ipaddress.IPv4Address(body[0:4])), struct.unpack("!H", body[8:10])[0]), used
    if fam >> 4 == 2 and len(body) >= 36:
        return "ok", (str(ipaddress.IPv6Address(body[0:16])), struct.unpack("!H", body[32:34])[0]), used
    return "ok", None, used


def proxied_server(trusted: list[str]) -> type[TelnetServerMccp2]:
    """Il server telnet che, se la connessione viene da uno degli indirizzi `trusted`, legge prima l'intestazione PROXY (v1 o v2) e
    prende da li' l'IP del client. Da un indirizzo fidato senza intestazione valida la connessione si chiude; da un altro l'intestazione
    non conta (resta l'IP del socket)."""

    class TelnetServerProxy(TelnetServerMccp2):
        """Vedi `proxied_server`."""

        _proxy_buffer: bytes | None = None

        def connection_made(self, transport: asyncio.BaseTransport) -> None:
            """Dopo la connessione: se il socket e' del proxy fidato si attende l'intestazione."""
            super().connection_made(transport)
            peer = transport.get_extra_info("peername")
            if peer and peer[0] in trusted:
                self._proxy_buffer = b""

        def data_received(self, data: bytes) -> None:
            """Finche' manca l'intestazione PROXY accumula; poi passa il resto al server telnet."""
            if self._proxy_buffer is None:
                return super().data_received(data)
            buf = self._proxy_buffer + data
            status, src, used = parse_proxy_header(buf)
            if status == "more":
                self._proxy_buffer = buf
                return None
            self._proxy_buffer = None
            if status == "bad":
                log.warning("Connessione dal proxy %s senza intestazione PROXY valida: chiusa.", self.get_extra_info("peername"))
                self._transport.close() if self._transport else None
                return None
            if src is not None:
                self._extra["peername"] = src
            return super().data_received(buf[used:]) if buf[used:] else None

    return TelnetServerProxy


def mssp_variables(server: "PachimudServer") -> dict[str, str | list[str]]:
    """Campi MSSP: quelli automatici (nome, giocatori, uptime, porta, versione), quelli di `protocols.mssp` e le sostituzioni
    di `protocols.mssp.variables` (un valore vuoto toglie il campo)."""
    cfg = server.cfg.protocols.mssp
    values: dict[str, str | list[str]] = {
        "NAME": server.cfg.server_name,
        "PLAYERS": str(server.player_count),
        "UPTIME": str(int(server.started_at)),
        "PORT": str(server.cfg.port),
        "CODEBASE": f"PachiMud {server.version}",
        "FAMILY": "DikuMUD",
        "STATUS": "Live",
        "GENRE": "Fantasy",
        "GAMEPLAY": "Hack and Slash",
        "LANGUAGE": cfg.language or LANGUAGE_NAMES.get(server.cfg.default_language, ""),
        "HOSTNAME": cfg.hostname,
        "WEBSITE": cfg.website,
        "CONTACT": cfg.contact,
        "CREATED": str(cfg.created) if cfg.created else "",
        "ANSI": "1",
        "UTF-8": "1",
        "GMCP": "1",
        "MCCP": "1" if server.cfg.protocols.mccp else "0",
    }
    values.update(cfg.variables)
    return {k: v for k, v in values.items() if v}


def offer_mssp(server: "PachimudServer", writer: WriterType) -> None:
    """Offre MSSP al client: se l'aveva gia' chiesto (`DO MSSP` prima della shell) i dati partono subito, altrimenti si
    dice `WILL MSSP` e partono quando risponde `DO`."""
    if not server.cfg.protocols.mssp.enabled:
        return

    def send() -> None:
        try:
            writer.send_mssp(mssp_variables(server))
        except Exception:  # un client strano non deve toccare il login
            log.exception("MSSP non inviato")

    if writer.local_option.enabled(MSSP):
        send()
        return
    original = writer.handle_do

    def handle_do(opt: bytes) -> bool:
        accepted = original(opt)
        if opt == MSSP and accepted:  # `local_option` si aggiorna appena questa funzione ritorna
            asyncio.get_running_loop().call_soon(send)
        return accepted

    writer.handle_do = handle_do
    writer.iac(WILL, MSSP)
