"""Estensione `pachimud.extras.market` (F10.11 D1): ruoli, raccolta, produzione, bancarella, inserzioni, compravendita, licenza; e, spenta, niente."""

import asyncio
import importlib
import itertools
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from fakes import NS
from typing import Any, cast

import pytest

from pachimud.character.character import Character
from pachimud import registries
from pachimud.command.registry import COMMANDS
from pachimud.extras.market.balance import balance
from pachimud.extras import market as extension_module
from pachimud.extras.market import rules, service
from pachimud.extras.market.schema import MarketProto
from pachimud.hooks import TAKE_REFUSALS
from pachimud.object.object import Object
from pachimud.object.schema.extra_fields import OBJECT_FIELDS
from pachimud.object.schema.loader_object import GenericProto

NOW = datetime(2026, 11, 26, tzinfo=UTC)
cmd: Any = None
"""Il modulo dei comandi, importato dalla fixture (a livello di modulo registrerebbe i comandi gia' alla raccolta dei test)."""


@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima."""
    global cmd
    snap = registries.snapshot()
    cmd = importlib.reload(importlib.import_module("pachimud.extras.market.commands"))
    importlib.reload(importlib.import_module("pachimud.extras.market.setup"))
    extension_module.register()
    yield
    registries.restore(snap)


def _proto(vnum: int, kind: str, name: str, market: MarketProto | None = None) -> GenericProto:
    return GenericProto(vnum=vnum, keywords=name, short_description=f"un {name}", long_description=name, object_type=cast(Any, kind),
                        wear_flags=["TAKE"], ext={"market": market} if market else {})


PROTOS = {
    1: _proto(1, "RAW_MATERIAL", "ferro", MarketProto(points=3)),
    2: _proto(2, "PROCESSED_MATERIAL", "lingotto", MarketProto(role=2, ingredients={1: 2}, points=10)),
    3: _proto(3, "MERCHANT", "spada", MarketProto(role=5, ingredients={2: 1}, points=20)),
}


ROOMS: dict[int, Any] = {}


def _room(vnum: int) -> Any:
    ROOMS[vnum] = NS(vnum=vnum, is_void=False, flags=["MARKET_STALLS"], characters_present=[], objects_present=[], echo=lambda *a, **k: None)
    return ROOMS[vnum]


@pytest.fixture
def srv(monkeypatch: Any) -> Any:
    ids = itertools.count(1)
    manager = NS(objects_protos=PROTOS, get_next_instance_id=lambda: next(ids))
    room = _room(1)
    world = NS(room=lambda vnum: ROOMS[vnum], object_manager=manager, pcs={}, the_room=room, market_board=None)
    monkeypatch.setattr("pachimud.server.instance._instance", world)

    async def noop(self: Any) -> None:
        return None

    monkeypatch.setattr(Character, "save_instance", noop)
    return world


def _pg(srv: Any, name: str, level: int = 40, points: int = 0, gold: int = 1000) -> tuple[Character, list[str]]:
    said: list[str] = []
    player = NS(language="en", t=lambda k, **a: k + "".join(f" {v}" for v in a.values()), send_message=said.append,
                tell=lambda *lines: said.extend(lines))
    c = Character(srv=srv, name=name, account_id=1, player=cast(Any, player), class_levels={"warrior": level}, level=level, gold=gold)
    c.ext["market"].data["points"] = points
    c.room = srv.the_room
    srv.pcs[name] = NS(character=c)
    return c, said


def _obj(vnum: int) -> Object:
    return Object.from_proto(PROTOS[vnum])


def test_ruoli_della_tabella_del_manuale() -> None:
    assert rules.role_of(5, 99999) == 0
    assert [rules.role_of(lv, pm) for lv, pm in balance.roles] == [1, 2, 3, 4, 5, 6, 7, 8]
    assert rules.role_of(40, 699) == 1  # servono livello e punti insieme
    assert rules.role_of(10, 99999) == 1
    assert rules.next_role(6, 100) == (2, 600, 11)
    assert rules.next_role(40, 99999) is None


def test_raccolta_produzione_e_ricette(srv: Any) -> None:
    c, _ = _pg(srv, "Ann", level=40, points=9500)
    ground = [_obj(1), _obj(1), _obj(2)]
    srv.the_room.objects_present = ground
    assert service.collect(c, ground[0], ground) is None
    assert service.collect(c, ground[0], ground) is None
    assert service.collect(c, ground[0], ground) == "not_raw"  # il lingotto non si raccoglie
    assert c.ext["market"].data["points"] == 9506 and c.ext["market"].data["stats"]["collected"] == 2 and len(service.stall(c)) == 2
    assert service.produce(c, _obj(3)) == "missing"  # manca il lingotto
    assert service.produce(c, _obj(2)) is None  # 2 ferri -> lingotto
    assert [o.vnum for o in service.stall(c)] == [2] and c.ext["market"].data["points"] == 9516
    assert service.produce(c, _obj(1)) == "no_recipe"
    assert service.produce(c, _obj(3)) is None and [o.vnum for o in service.stall(c)] == [3]


def test_il_ruolo_basso_non_produce(srv: Any) -> None:
    c, _ = _pg(srv, "Bea", level=8)
    assert service.produce(c, _obj(2)) == "role"
    low, _ = _pg(srv, "Cia", level=3)
    assert service.access(low) == "level"


def test_bancarella_piena_e_dono(srv: Any) -> None:
    c, _ = _pg(srv, "Dan")
    service.put_stall(c, [_obj(1) for _ in range(balance.stall_limit)])
    ground = [_obj(1)]
    assert service.collect(c, ground[0], ground) == "full"
    assert service.donate(c, 0) is None and len(service.stall(c)) == balance.stall_limit - 1
    assert service.donate(c, 99) == "no_item"


def test_compravendita_punti_solo_se_nuovo(srv: Any) -> None:
    a, _ = _pg(srv, "Ann", level=20)
    b, _ = _pg(srv, "Bob", level=20)
    service.put_stall(a, [_obj(1)])
    assert service.post(a, srv, "sell", 1, 100) is None and service.post(a, srv, "sell", 1, 0) == "price"
    assert service.post(a, srv, "sell", 2, 100) == "no_item"
    ls = service.board_of(srv).current()[0]
    assert service.trade(a, b, ls.vnum, ls.used, ls.price) is None
    assert (a.gold, b.gold) == (1100, 900) and a.ext["market"].data["points"] == 3 and b.ext["market"].data["points"] == 3  # nuovo: punti a entrambi
    assert [o.vnum for o in service.stall(b)] == [1] and service.stall(a) == []
    assert service.trade(b, a, 1, True, 50) is None  # ora e' usato: niente punti
    assert a.ext["market"].data["points"] == 3 and b.ext["market"].data["points"] == 3 and a.ext["market"].data["traded"] == 2
    assert service.trade(b, a, 1, True, 50) == "gone"
    assert service.trade(a, a, 1, True, 5) == "self"


def test_vendita_oltre_il_tetto_delle_monete_e_rifiutata_senza_perdere_nulla(srv: Any) -> None:
    """La borsa ha il tetto a 32 bit: se il venditore non ci sta piu' con il prezzo lo scambio non si fa, e oggetto e oro restano."""
    from pachimud.character.character import MAX_COUNTER

    a, _ = _pg(srv, "Ann", level=20, gold=MAX_COUNTER - 50)
    b, _ = _pg(srv, "Bob", level=20)
    service.put_stall(a, [_obj(1)])
    assert service.trade(a, b, 1, False, 100) == "seller_full"
    assert (a.gold, b.gold) == (MAX_COUNTER - 50, 1000) and [o.vnum for o in service.stall(a)] == [1] and service.stall(b) == []
    assert service.trade(a, b, 1, False, 50) is None and a.gold == MAX_COUNTER  # esattamente al tetto va bene


def test_oggetto_da_mercante_solo_dal_mercante_e_va_nell_inventario(srv: Any) -> None:
    art, _ = _pg(srv, "Art", level=36, points=9500)
    mer, _ = _pg(srv, "Mer", level=40, points=14500)
    buyer, _ = _pg(srv, "Buy", level=10)
    service.put_stall(art, [_obj(3)])
    assert service.post(art, srv, "sell", 3, 500) == "merchant_only"
    service.put_stall(mer, [_obj(3)])
    assert service.post(mer, srv, "sell", 3, 500) is None
    assert service.trade(mer, buyer, 3, False, 500) is None
    assert [o.vnum for o in buyer.inventory] == [3] and service.stall(buyer) == [] and buyer.ext["market"].data["points"] == 0
    poor, _ = _pg(srv, "Poor", level=10, gold=1)
    service.put_stall(mer, [_obj(3)])
    assert service.trade(mer, poor, 3, False, 500) == "no_gold"


def test_trattengo_e_licenza_di_mercante(srv: Any) -> None:
    mer, _ = _pg(srv, "Mer", level=40, points=14500)
    service.put_stall(mer, [_obj(3) for _ in range(6)])
    assert service.role(mer, NOW) == 8 and mer.ext["market"].data["licence"]
    for _ in range(balance.keep_limit):
        assert service.keep(mer, 0, NOW) is None
    assert service.keep(mer, 0, NOW) == "keep_limit" and len(mer.inventory) == 5
    later = datetime.fromisoformat(mer.ext["market"].data["licence"]) + timedelta(days=balance.licence_days, minutes=1)
    assert rules.licence_suspended(mer.ext["market"].data, later)  # 15 giorni e 0 transazioni: sospesa
    assert service.access(mer, at=later) == "suspended" and service.access(mer, full=False, at=later) is None
    mer.ext["market"].data.update(traded=5, prestige=77)
    service.role(mer, later)  # rinnovo: l'albo d'oro registra il prestigio e si riparte da zero
    assert (mer.ext["market"].data["best"], mer.ext["market"].data["prestige"], mer.ext["market"].data["traded"], mer.ext["market"].data["kept"]) == (77, 0, 0, 0)
    assert not rules.licence_suspended(mer.ext["market"].data, later)


def test_inserzioni_si_azzerano_dopo_4_ore(srv: Any) -> None:
    a, _ = _pg(srv, "Ann")
    assert service.post(a, srv, "buy", 1, 10) is None
    board = service.board_of(srv)
    assert len(board.current()) == 1
    assert board.current(datetime.now(UTC) + timedelta(hours=balance.board_hours, minutes=1)) == []


def test_comando_accetto_chiude_se_presenti_e_avvisa_se_assenti(srv: Any) -> None:
    a, said_a = _pg(srv, "Ann", level=20)
    b, said_b = _pg(srv, "Bob", level=20)
    service.put_stall(a, [_obj(1)])
    asyncio.run(cmd.market(a, "vendo", "ferro", "100"))
    asyncio.run(cmd.market(b, "accetto", "1"))
    assert [o.vnum for o in service.stall(b)] == [1] and b.gold == 900
    a.room = _room(2)  # Ann se ne va: Bob non puo' concludere, lei viene avvisata
    service.put_stall(b, [_obj(1)])
    asyncio.run(cmd.market(b, "vendo", "ferro", "10"))
    asyncio.run(cmd.market(a, "accetto", "1"))
    assert any("interested" in line for line in said_b)
    assert a.gold == 1100


def test_comandi_di_consultazione(srv: Any) -> None:
    a, said = _pg(srv, "Ann", level=20)
    srv.the_room.flags = []
    asyncio.run(cmd.market(a, "inserzioni"))
    assert "not_stalls" in said[-1]
    asyncio.run(cmd.market(a, "statistiche"))
    asyncio.run(cmd.market(a, "chi"))
    assert any("Ann" in line for line in said)
    low, said_low = _pg(srv, "Low", level=2)
    asyncio.run(cmd.market(low, "chi"))
    assert "errors.level" in said_low[-1]


def test_prendo_di_una_materia_prima_rimanda_al_mercato(srv: Any) -> None:
    assert rules.category(_obj(1)) == rules.RAW and rules.category(_obj(3)) == rules.MERCHANT_GOOD
    plain = Object.from_proto(_proto(9, "TRASH", "sasso"))
    assert rules.category(plain) is None


def test_object_field_and_take_refusal_are_registered_and_switched_off_nothing_exists() -> None:
    raw = {"vnum": 9, "keywords": "x", "short_description": "x", "long_description": "x", "object_type": "TRASH", "market": {"role": 3}}
    proto = GenericProto.model_validate(raw)
    assert proto.ext["market"].role == 3 and "market" in OBJECT_FIELDS and TAKE_REFUSALS
    registries.unregister_module("pachimud.extras.market")
    assert "market" not in COMMANDS and "mercato" not in COMMANDS and "market" not in OBJECT_FIELDS and not TAKE_REFUSALS
    with pytest.raises(Exception):  # spento, `market:` e' un campo sconosciuto del prototipo
        GenericProto.model_validate(raw)
