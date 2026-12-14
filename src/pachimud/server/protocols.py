"""MSSP (MUD Server Status Protocol): i dati che i siti di elenco dei MUD chiedono al server, offerti a chi lo negozia; il server telnet
che offre solo MCCP2 (`TelnetServerMccp2`)."""

import asyncio
from logging import getLogger
from typing import TYPE_CHECKING, Any

from telnetlib3.server import TelnetServer
from telnetlib3.stream_writer import TelnetWriterUnicode as WriterType
from telnetlib3.telopt import MCCP3_COMPRESS, MSSP, WILL

if TYPE_CHECKING:
    from pachimud.server.pachimud_server import PachimudServer

log = getLogger(__name__)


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
        "LANGUAGE": cfg.language,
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

    writer.handle_do = handle_do  # type: ignore[method-assign]
    writer.iac(WILL, MSSP)
