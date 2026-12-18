"""Difese del server (`server/security.py`): blocchi di login, connessioni, creazione di account, raffiche di comandi, MSSP."""

import gc
import sys
from fakes import NS

import pytest

from pachimud.config.schema.pachimud import MsspConfig, SecurityConfig
from pachimud.server import player as player_mod
from pachimud.server.player import Player
from pachimud.server.pachimud_server import PachimudServer
from pachimud.server.protocols import mssp_variables, offer_mssp
from pachimud.server.security import RateBucket, Security, Throttle, client_ip, minutes_left


class Clock:
    """Orologio finto: si avanza a mano."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_throttle_locks_after_max_failures_then_doubles_and_clears() -> None:
    clock = Clock()
    t = Throttle(max_failures=3, window=60, lockout=100, lockout_max=350, max_entries=2000, clock=clock)
    assert [t.fail("ip"), t.fail("ip"), t.fail("ip")] == [0.0, 0.0, 100.0]
    assert t.locked("ip") == 100
    clock.now += 101
    assert t.locked("ip") == 0
    assert [t.fail("ip"), t.fail("ip"), t.fail("ip")] == [0.0, 0.0, 200.0]  # secondo blocco: il doppio
    clock.now += 201
    assert [t.fail("ip"), t.fail("ip"), t.fail("ip")] == [0.0, 0.0, 350.0]  # tetto
    t.clear("ip")
    assert t.locked("ip") == 0 and t.fail("ip") == 0.0


def test_throttle_never_tracks_more_than_max_entries_and_keeps_the_locked_ones() -> None:
    """Molti indirizzi (IPv6) con errori non scaduti non fanno crescere la memoria senza limite: oltre `max_entries` si buttano le
    voci piu' vecchie, prima quelle non bloccate."""
    clock = Clock()
    t = Throttle(max_failures=1, window=60, lockout=100, lockout_max=100, clock=clock, max_entries=4)
    t.fail("bloccato")  # un solo errore basta: blocco di 100 secondi
    t.max_failures = 3
    for i in range(20):
        clock.now += 1
        t.fail(f"ip{i}")
    assert len(t.entries) == 4 and t.locked("bloccato") > 0
    assert "ip19" in t.entries and "ip0" not in t.entries  # restano i piu' recenti


def test_security_passes_max_tracked_to_both_throttles() -> None:
    s = Security(SecurityConfig(max_tracked=77))
    assert s.by_ip.max_entries == s.by_account.max_entries == 77


def test_throttle_failures_expire_with_the_window() -> None:
    clock = Clock()
    t = Throttle(max_failures=3, window=60, lockout=100, lockout_max=100, max_entries=2000, clock=clock)
    t.fail("ip")
    t.fail("ip")
    clock.now += 61
    assert t.fail("ip") == 0.0  # i primi due sono scaduti


def test_rate_bucket_burst_refill_and_flood() -> None:
    clock = Clock()
    b = RateBucket(rate=2, burst=3, flood=4, clock=clock)
    assert [b.take() for _ in range(3)] == [True, True, True]
    assert not b.take() and b.dropped == 1 and not b.should_disconnect
    clock.now += 1  # due gettoni
    assert b.take() and b.take() and b.dropped == 0
    assert [b.take() for _ in range(4)] == [False] * 4 and b.should_disconnect


def test_connections_per_ip_and_exempt_localhost() -> None:
    sec = Security(SecurityConfig(max_connections_per_ip=2))
    assert sec.connect("1.1.1.1") is None and sec.connect("1.1.1.1") is None
    assert sec.connect("1.1.1.1") == "crowded"
    sec.disconnect("1.1.1.1")
    assert sec.connect("1.1.1.1") is None
    for _ in range(5):
        assert sec.connect("127.0.0.1") is None  # esentato


def test_login_lock_blocks_new_connections_and_the_account_only_from_that_ip() -> None:
    clock = Clock()
    sec = Security(SecurityConfig(login_max_failures=3, account_max_failures=4), clock=clock)
    assert [sec.login_failed("9.9.9.9", "Ann") for _ in range(3)] == [0.0, 0.0, 300.0]
    assert sec.connect("9.9.9.9") == "locked"
    assert sec.locked("9.9.9.9") == 300 and sec.locked("8.8.8.8") == 0
    for _ in range(10):  # un altro IP non puo' bloccare l'account (D24: nemmeno un immortale)
        sec.login_failed("8.8.8.8", "ann")
    assert sec.locked("7.7.7.7", "ANN") == 0 and sec.locked("9.9.9.9", "ann") == 300  # coppia account+IP, senza distinguere le maiuscole
    sec.login_ok("9.9.9.9", "ann")
    assert sec.by_account.locked(sec._pair("9.9.9.9", "ann")) == 0
    assert sec.locked("9.9.9.9") == 300  # l'IP no: un login riuscito non azzera i tentativi fatti sugli account altrui


def test_localhost_never_locked_but_account_counter_still_applies() -> None:
    sec = Security(SecurityConfig(login_max_failures=1, account_max_failures=2))
    assert sec.login_failed("127.0.0.1", "ann") == 0.0 and sec.locked("127.0.0.1") == 0
    assert sec.login_failed("127.0.0.1", "ann") == 300.0


def test_account_creation_cap_per_hour() -> None:
    clock = Clock()
    sec = Security(SecurityConfig(max_accounts_per_ip_hour=2), clock=clock)
    for _ in range(2):
        assert sec.can_create_account("1.1.1.1")
        sec.account_created("1.1.1.1")
    assert not sec.can_create_account("1.1.1.1") and sec.can_create_account("2.2.2.2")
    clock.now += 3601
    assert sec.can_create_account("1.1.1.1")


def test_disabled_security_lets_everything_through() -> None:
    sec = Security(SecurityConfig(enabled=False, max_connections_per_ip=1))
    assert sec.connect("1.1.1.1") is None and sec.connect("1.1.1.1") is None
    assert [sec.login_failed("1.1.1.1", "ann") for _ in range(20)] == [0.0] * 20
    assert sec.locked("1.1.1.1", "ann") == 0 and sec.new_bucket() is None and sec.can_create_account("1.1.1.1")


def test_client_ip_and_minutes() -> None:
    assert client_ip(NS(get_extra_info=lambda name: ("10.0.0.5", 1234))) == "10.0.0.5"
    assert client_ip(NS(get_extra_info=lambda name: None)) == "?"
    assert minutes_left(5) == 1 and minutes_left(300) == 5


def test_player_mai_collegato_si_distrugge_senza_eccezioni() -> None:
    """Un `Player` senza server ne' connessione (come quelli fatti a mano nei test) sparisce senza eccezioni ignorate:
    la connessione si chiude solo dai percorsi espliciti, non dal distruttore."""
    ignored: list[object] = []
    old, sys.unraisablehook = sys.unraisablehook, ignored.append
    try:
        p = Player.__new__(Player)
        del p
        gc.collect()
    finally:
        sys.unraisablehook = old
    assert ignored == []


def _fake_player(bucket: RateBucket | None, level: int, monkeypatch: pytest.MonkeyPatch) -> tuple[Player, list[str]]:
    said: list[str] = []
    p = Player.__new__(Player)
    p.__dict__.update(bucket=bucket, character=NS(name="Zed"), ip="1.1.1.1")
    p.t = lambda key, **kw: key
    p.tell = lambda *lines: said.extend(lines)
    monkeypatch.setattr(player_mod, "max_level", lambda ch: level)
    return p, said


def test_player_drops_excess_commands_and_warns_once(monkeypatch) -> None:
    p, said = _fake_player(RateBucket(rate=0.0001, burst=2, flood=5, clock=Clock()), 1, monkeypatch)
    assert [p.throttled() for _ in range(5)] == [False, False, True, True, True]
    assert said == ["errors.rate_limited"]  # un avviso per raffica
    assert p.bucket and not p.bucket.should_disconnect


def test_immortals_and_unlimited_connections_are_not_throttled(monkeypatch) -> None:
    p, said = _fake_player(RateBucket(rate=0.0001, burst=1, flood=5, clock=Clock()), 100, monkeypatch)
    assert [p.throttled() for _ in range(10)] == [False] * 10 and said == []
    p, _ = _fake_player(None, 1, monkeypatch)
    assert not p.throttled()


class FakeWriter:
    """Trasporto telnet minimo per MSSP: `DO MSSP` si simula chiamando `handle_do`."""

    def __init__(self, mssp_already: bool = False) -> None:
        self.sent: list[dict] = []
        self.iacs: list[tuple] = []
        self.local_option = NS(enabled=lambda opt: mssp_already)
        self.handle_do = lambda opt: True

    def iac(self, *args) -> None:
        self.iacs.append(args)

    def send_mssp(self, variables: dict) -> None:
        self.sent.append(variables)


def _server(default_language: str = "en", **mssp) -> NS:
    cfg = NS(server_name="Test", port=6101, default_language=default_language, protocols=NS(mssp=MsspConfig(**mssp), mccp=True))
    return NS(cfg=cfg, player_count=3, started_at=1700000000.0, version="1.2.3")


def test_mssp_variables_automatic_configured_and_overridden() -> None:
    values = mssp_variables(_server(website="https://x.example", variables={"GENRE": "Horror", "ANSI": ""}))
    assert values["NAME"] == "Test" and values["PLAYERS"] == "3" and values["UPTIME"] == "1700000000"
    assert values["PORT"] == "6101" and values["CODEBASE"] == "PachiMud 1.2.3" and values["WEBSITE"] == "https://x.example"
    assert values["GENRE"] == "Horror" and "ANSI" not in values and "HOSTNAME" not in values and "CONTACT" not in values


@pytest.mark.parametrize(("default_language", "configured", "expected"), [
    ("en", "", "English"), ("it", "", "Italian"), ("de", "", None), ("en", "Latin", "Latin"),
])
def test_mssp_language_follows_the_default_language_unless_configured(default_language: str, configured: str, expected: str | None) -> None:
    """`LANGUAGE` e' quello di `protocols.mssp.language` o, se vuoto, la lingua di serie del server; per una lingua che non si conosce manca."""
    assert mssp_variables(_server(default_language, language=configured)).get("LANGUAGE") == expected


def test_mssp_players_do_not_include_invisible_immortals() -> None:
    """`PLAYERS` e' pubblico: chi lo interroga non deve accorgersi di un immortale con `invisible`."""
    pcs = {i: NS(character=NS(invis_level=level)) for i, level in enumerate([0, 0, 51])}
    assert PachimudServer.player_count.fget(NS(pcs=pcs)) == 2  # type: ignore[attr-defined, arg-type]


async def test_offer_mssp_sends_after_client_says_do() -> None:
    from telnetlib3.telopt import MSSP, WILL

    w = FakeWriter()
    offer_mssp(_server(), w)  # type: ignore[arg-type]
    assert w.iacs == [(WILL, MSSP)] and w.sent == []
    assert w.handle_do(MSSP) is True  # il client risponde DO MSSP
    import asyncio

    await asyncio.sleep(0)
    assert len(w.sent) == 1 and w.sent[0]["NAME"] == "Test"
    w.handle_do(b"\x01")  # altre opzioni: nessun invio
    await asyncio.sleep(0)
    assert len(w.sent) == 1


def test_offer_mssp_immediate_when_already_negotiated_and_off_when_disabled() -> None:
    w = FakeWriter(mssp_already=True)
    offer_mssp(_server(), w)  # type: ignore[arg-type]
    assert len(w.sent) == 1 and w.iacs == []
    w = FakeWriter()
    offer_mssp(_server(enabled=False), w)  # type: ignore[arg-type]
    assert w.sent == [] and w.iacs == []
