"""Protocollo PROXY v1/v2: lettura dell'intestazione e server che prende l'IP del client da un proxy fidato."""

import struct
from fakes import NS
from typing import Any

import pytest

from pachimud.server.protocols import V2_SIGNATURE, parse_proxy_header, proxied_server

V1 = b"PROXY TCP4 203.0.113.9 10.0.0.1 51000 6000\r\n"


def v2(src: bytes = bytes([203, 0, 113, 9]), cmd: int = 0x21) -> bytes:
    body = src + bytes([10, 0, 0, 1]) + struct.pack("!HH", 51000, 6000)
    return V2_SIGNATURE + bytes([cmd, 0x11]) + struct.pack("!H", len(body)) + body


def test_v1_v2_e_casi_limite() -> None:
    assert parse_proxy_header(V1 + b"ciao") == ("ok", ("203.0.113.9", 51000), len(V1))
    assert parse_proxy_header(b"PROXY TCP6 2001:db8::1 ::2 1 2\r\n")[1] == ("2001:db8::1", 1)
    assert parse_proxy_header(b"PROXY UNKNOWN\r\n") == ("ok", None, 15)
    assert parse_proxy_header(v2() + b"x") == ("ok", ("203.0.113.9", 51000), len(v2()))
    assert parse_proxy_header(v2(cmd=0x20))[1] is None  # LOCAL
    assert parse_proxy_header(V1[:10])[0] == "more" and parse_proxy_header(v2()[:20])[0] == "more" and parse_proxy_header(b"PRO")[0] == "more"
    assert parse_proxy_header(b"\xff\xfb\x01 ciao ciao ciao")[0] == "bad"
    assert parse_proxy_header(b"PROXY TCP4 999.1.1.1 1.1.1.1 1 2\r\n")[0] == "bad"
    assert parse_proxy_header(b"PROXY " + b"x" * 120)[0] == "bad"


def _conn(peer: str, trusted: list[str], monkeypatch: pytest.MonkeyPatch) -> Any:
    cls = proxied_server(trusted)
    seen: list[bytes] = []
    closed: list[bool] = []
    server = cls.__new__(cls)
    server._extra = {}
    server._transport = NS(close=lambda: closed.append(True), get_extra_info=lambda n, d=None: (peer, 1234) if n == "peername" else d)
    server._proxy_buffer = b"" if peer in trusted else None  # type: ignore[attr-defined]
    server.get_extra_info = lambda n, d=None: server._extra.get(n, server._transport.get_extra_info(n, d))  # type: ignore[method-assign]
    monkeypatch.setattr(cls.__mro__[1], "data_received", lambda self, data: seen.append(data))
    return server, seen, closed


def test_il_proxy_fidato_da_l_ip_vero(monkeypatch: pytest.MonkeyPatch) -> None:
    server, seen, closed = _conn("10.0.0.1", ["10.0.0.1"], monkeypatch)
    server.data_received(V1[:8])
    server.data_received(V1[8:] + b"ciao")
    assert server.get_extra_info("peername") == ("203.0.113.9", 51000) and seen == [b"ciao"] and not closed
    server.data_received(b"altro")
    assert seen == [b"ciao", b"altro"]
    server, seen, closed = _conn("10.0.0.1", ["10.0.0.1"], monkeypatch)
    server.data_received(b"\xff\xfb\x01 niente intestazione")
    assert closed == [True] and seen == []
    server, seen, closed = _conn("198.51.100.5", ["10.0.0.1"], monkeypatch)  # non fidato: l'intestazione e' solo dati
    server.data_received(V1)
    assert server.get_extra_info("peername") == ("198.51.100.5", 1234) and seen == [V1]


def test_con_un_socket_vero() -> None:
    import asyncio

    import telnetlib3

    async def go() -> list[str]:
        ips: list[str] = []

        async def shell(reader: Any, writer: Any) -> None:
            ips.append(writer.get_extra_info("peername")[0])
            writer.close()

        server = await telnetlib3.create_server(host="127.0.0.1", port=0, shell=shell, protocol_factory=proxied_server(["127.0.0.1"]), connect_maxwait=0.2)
        port = server.sockets[0].getsockname()[1]  # type: ignore[index]
        _, w = await asyncio.open_connection("127.0.0.1", port)
        w.write(V1 + b"\r\n")
        await w.drain()
        await asyncio.sleep(0.6)
        w.close()
        server.close()
        return ips

    assert asyncio.run(go()) == ["203.0.113.9"]


def test_v2_ipv6_famiglia_sconosciuta_e_versione_o_comando_errati() -> None:
    def header(cmd: int, fam: int, body: bytes) -> bytes:
        return V2_SIGNATURE + bytes([cmd, fam]) + struct.pack("!H", len(body)) + body

    six = bytes.fromhex("20010db8000000000000000000000001")
    body6 = six + bytes(16) + struct.pack("!HH", 51000, 6000)
    assert parse_proxy_header(header(0x21, 0x21, body6)) == ("ok", ("2001:db8::1", 51000), 16 + 36)
    assert parse_proxy_header(header(0x21, 0x31, body6)) == ("ok", None, 16 + 36)  # famiglia UNIX: nessun indirizzo
    assert parse_proxy_header(header(0x21, 0x11, b"corto")) == ("ok", None, 16 + 5)  # IPv4 con un corpo troppo corto
    assert parse_proxy_header(header(0x21, 0x21, body6[:12])) == ("ok", None, 16 + 12)  # IPv6 con un corpo troppo corto
    assert parse_proxy_header(header(0x31, 0x11, body6))[0] == "bad"  # versione 3
    assert parse_proxy_header(header(0x22, 0x11, body6))[0] == "bad"  # comando ne' LOCAL ne' PROXY
