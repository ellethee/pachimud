"""Banca estesa (accredito, cassetta, rendiconto, pago) su un DB di prova in memoria."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace as NS
from typing import Any, cast

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import pachimud.account.models  # noqa: F401
import pachimud.character.models  # noqa: F401
from pachimud.account.models import Account
from pachimud.character import banking
from pachimud.character.character import Character
from pachimud.character.classes.base_class import BaseClass
from pachimud.character.enums import Sex
from pachimud.character.models import PlayerCharacter
from pachimud.command import bank
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.database.base import Base


@pytest.fixture
def srv(monkeypatch: Any) -> Any:
    """Un server finto con un DB SQLite in memoria con le tabelle vere."""
    engine = create_async_engine("sqlite+aiosqlite://")

    async def create() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(create())
    factory = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def get_session():  # noqa: ANN202
        async with factory() as session:
            yield session

    room = NS(vnum=1, is_void=False, flags=["BANK"], characters_present=[], objects_present=[], echo=lambda *a, **k: None)
    classes = NS(classes={p.stem: BaseClass.load_from_yaml(p) for p in (PACKAGED_DEFINITIONS / "classes").glob("*.yaml")})
    world = NS(get_session=get_session, pcs={}, linkdead={}, room=lambda vnum: room, the_room=room, class_manager=classes)
    monkeypatch.setattr("pachimud.server.instance._instance", world)
    return world


@pytest.fixture(autouse=True)
def _no_db(monkeypatch: Any) -> None:
    """`save_instance` non scrive: i conti offline si provano sulle righe, quelli online in memoria."""

    async def noop(self: Any) -> None:
        return None

    monkeypatch.setattr(Character, "save_instance", noop)


def _pg(srv: Any, name: str = "Bo", account_id: int = 1, online: bool = True, **kw: Any) -> tuple[Character, list[str]]:
    said: list[str] = []
    player = NS(language="en", t=lambda k, **a: k + "".join(f" {v}" for v in a.values()), send_message=said.append,
                tell=lambda *lines: said.extend(lines))
    kw.setdefault("class_levels", {"warrior": 5})
    c = Character(srv=srv, name=name, account_id=account_id, player=cast(Any, player), **kw)
    c.room = srv.the_room
    if online:
        srv.pcs[name] = NS(character=c)
    return c, said


def _row(srv: Any, name: str, account_id: int = 1, bank_gold: int = 0, levels: dict[str, int] | None = None) -> None:
    """Un personaggio che non e' nel mondo, solo nel DB."""

    async def add() -> None:
        async with srv.get_session() as session:
            if await session.get(Account, account_id) is None:
                session.add(Account(id=account_id, username=f"u{account_id}", password_hash="x"))
            session.add(PlayerCharacter(name=name, account_id=account_id, class_id="warrior", race_id="human",
                                        class_levels=levels or {"warrior": 5}, bank_gold=bank_gold, sex=Sex.MALE,
                                        hit_points_current=10, hit_points_max=10, mana_current=0, mana_max=0,
                                        strength=10, dexterity=10, constitution=10, intelligence=10, wisdom=10, charisma=10))
            await session.commit()

    asyncio.run(add())


def _balance(srv: Any, name: str) -> int:
    async def read() -> int:
        async with srv.get_session() as session:
            return (await session.execute(select(PlayerCharacter.bank_gold).where(PlayerCharacter.name == name))).scalar_one()

    return asyncio.run(read())


def test_la_tabella_dei_costi() -> None:
    fee = banking.transfer_fee
    assert [fee(a, True) for a in (5_000, 5_001, 100_000, 100_001, 5_000_000, 7_000_000, 10_000_000, 10_000_001)] == [
        0, 100, 2_000, 4_000, 200_000, 420_000, 700_000, 800_000]
    assert [fee(a, False) for a in (5_000, 5_001, 100_000, 100_001, 5_000_000, 7_000_000, 10_000_000, 10_000_001)] == [
        0, 50, 1_000, 3_000, 150_000, 280_000, 400_000, 500_000]
    assert 100_000 - fee(100_000, True) == 98_000  # 2% di commissione


def test_il_limite_giornaliero_riparte_col_nuovo_giorno() -> None:
    assert banking.transfers_left("", 0, "2026-11-26") == 5
    assert banking.transfers_left("2026-11-26", 2, "2026-11-26") == 3
    assert banking.transfers_left("2026-11-26", 9, "2026-11-26") == 0
    assert banking.transfers_left("2026-11-25", 5, "2026-11-26") == 5


def test_accredito_a_un_personaggio_connesso_dello_stesso_profilo(srv: Any) -> None:
    a, said = _pg(srv, "Bo", 1, bank_gold=100_000)
    b, b_said = _pg(srv, "Ugo", 1, class_levels={"warrior": 5})
    b.bank_gold = 0
    asyncio.run(bank.credit(a, "100000", "ugo"))  # 100.000 monete costano il 2%: ne arrivano 98.000
    assert (a.bank_gold, b.bank_gold, a.transfer_count) == (0, 98_000, 1)
    assert said[0].startswith("commands.bank.credit.ok") and "98000" in said[2] and "2000" in said[3]
    assert "commands.bank.credit.received" in b_said[0]


def test_accredito_ad_un_altro_profilo_costa_meno_e_vale_anche_offline(srv: Any) -> None:
    a, said = _pg(srv, "Bo", 1, bank_gold=100_000)
    _row(srv, "Cleo", account_id=2, levels={"cleric": 10})
    asyncio.run(bank.credit(a, "100000", "CLEO"))
    assert (a.bank_gold, _balance(srv, "Cleo")) == (0, 99_000)


def test_accredito_rifiuti(srv: Any) -> None:
    a, said = _pg(srv, "Bo", 1, bank_gold=5_000)
    asyncio.run(bank.credit(a, "100"))  # manca il beneficiario
    assert said[-1].startswith("commands.bank.credit.usage")
    asyncio.run(bank.credit(a, "9999", "ugo"))
    assert said[-1].startswith("commands.bank.errors.not_enough_bank")
    asyncio.run(bank.credit(a, "100", "nessuno"))
    assert said[-1].startswith("commands.bank.credit.errors.no_such_player")
    asyncio.run(bank.credit(a, "100", "bo"))
    assert said[-1].startswith("commands.bank.credit.errors.self")
    _row(srv, "Piccolo", account_id=2, levels={"warrior": 1}, bank_gold=39_990)  # tetto 40.000: non ci sta
    asyncio.run(bank.credit(a, "1000", "piccolo"))
    assert said[-1].startswith("commands.bank.credit.errors.receiver") and a.bank_gold == 5_000 and _balance(srv, "Piccolo") == 39_990
    _row(srv, "Monaco", account_id=2, levels={"monk": 10})
    asyncio.run(bank.credit(a, "1000", "monaco"))
    assert said[-1].startswith("commands.bank.credit.errors.receiver")
    srv.the_room.flags = []
    asyncio.run(bank.credit(a, "100", "ugo"))
    assert said[-1].startswith("commands.bank.errors.not_here")


def test_cinque_accrediti_al_giorno(srv: Any) -> None:
    a, said = _pg(srv, "Bo", 1, bank_gold=100_000, class_levels={"warrior": 20})
    b, _ = _pg(srv, "Ugo", 2, class_levels={"warrior": 20})
    for _i in range(5):
        asyncio.run(bank.credit(a, "1000", "ugo"))
    assert (a.bank_gold, b.bank_gold, a.transfer_count) == (95_000, 5_000, 5)  # fino a 5.000 monete e' gratis
    asyncio.run(bank.credit(a, "1000", "ugo"))
    assert said[-1].startswith("commands.bank.credit.daily_limit") and a.bank_gold == 95_000
    a.transfer_day = "2000-01-01"  # un altro giorno: si riparte
    asyncio.run(bank.credit(a, "1000", "ugo"))
    assert a.bank_gold == 94_000 and a.transfer_count == 1


# --- cassetta di sicurezza -------------------------------------------------------------------------------------------------

def _thing(name: str = "spada", vnum: int = 7, rent_per_day: int = 10, **kw: Any) -> Any:
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import GenericProto

    return Object(GenericProto(vnum=vnum, object_type="TRASH", keywords=name, short_description=f"la {name}", long_description="l",
                               rent=rent_per_day, cost=100, **kw))


def test_la_cassetta_si_compra_per_due_milioni_e_si_vede(srv: Any) -> None:
    c, said = _pg(srv, gold=1_999_999)
    asyncio.run(bank.safebox(c))
    assert said[-1].startswith("commands.bank.safebox.none") and c.safe_box is None
    asyncio.run(bank.safebox(c, "acquista"))
    assert said[-1].startswith("commands.bank.errors.box_no_money") and c.gold == 1_999_999
    c.gold = 2_500_000
    asyncio.run(bank.safebox(c, "acquista"))
    assert c.safe_box == [] and c.gold == 500_000
    asyncio.run(bank.safebox(c, "acquista"))
    assert said[-1].startswith("commands.bank.errors.box_owned") and c.gold == 500_000
    asyncio.run(bank.safebox(c))
    assert said[-2].startswith("commands.bank.safebox.header") and said[-1].startswith("commands.bank.safebox.empty")


def test_deposito_e_prelievo_di_oggetti_con_due_posti(srv: Any) -> None:
    c, said = _pg(srv)
    c.inventory.append(_thing("spada"))
    asyncio.run(bank.deposit(c, "spada"))
    assert said[-1].startswith("commands.bank.errors.no_safebox") and len(c.inventory) == 1  # senza cassetta
    c.safe_box = []
    c.inventory.extend([_thing("elmo", 8), _thing("scudo", 9)])
    for word in ("spada", "elmo", "scudo"):
        asyncio.run(bank.deposit(c, word))
    assert [o.keywords for o in c.safe_box] == ["spada", "elmo"] and [o.keywords for o in c.inventory] == ["scudo"]
    assert said[-1].startswith("commands.bank.errors.box_full")
    asyncio.run(bank.withdraw(c, "elmo"))
    assert [o.keywords for o in c.safe_box] == ["spada"] and len(c.inventory) == 2
    asyncio.run(bank.withdraw(c, "nulla"))
    assert said[-1].startswith("commands.bank.errors.no_item")
    c.inventory.append(_thing("maledetta", 10, extra_flags=["NODROP"]))
    asyncio.run(bank.deposit(c, "maledetta"))
    assert said[-1].startswith("commands.bank.errors.cannot_part") and len(c.safe_box) == 1


def test_gli_oggetti_in_cassetta_costano_d_affitto_e_la_banca_copre_il_conto() -> None:
    from datetime import UTC, datetime, timedelta

    from pachimud.character import rent

    c = Character(name="Bo", gold=0, bank_gold=500, class_levels={"warrior": 5})
    c.safe_box = [_thing("spada", rent_per_day=40)]
    c.inventory.append(_thing("elmo", 8, rent_per_day=10))
    assert rent.safe_box_cost(c) == 40
    now = datetime.now(UTC)
    c.gold = 20
    rent.start(c, rent.RentOffer(cost=100), now - timedelta(days=2))  # 200 monete di conto, ne ha 20
    messages = rent.apply_on_login(c, now)
    assert messages[1] == ("commands.reception.bank_paid", {"amount": 180}) and (c.gold, c.bank_gold) == (0, 320)
    assert c.inventory and c.safe_box  # niente e' stato venduto
    rent.start(c, rent.RentOffer(cost=1000), now - timedelta(days=1))
    c.inventory.append(_thing("scudo", 9))
    assert rent.apply_on_login(c, now)[-1][0] == "commands.reception.sold" and c.bank_gold == 0
    assert not c.inventory and len(c.safe_box) == 1  # la cassetta non si vende mai


def test_la_cassetta_si_salva_e_si_ricarica(srv: Any) -> None:
    from itertools import count

    proto = _thing().proto
    ids = count(1)
    srv.object_manager = NS(objects_protos={7: proto}, get_next_instance_id=lambda: next(ids))

    async def go() -> Character:
        async with srv.get_session() as session:
            session.add(Account(id=1, username="u", password_hash="x"))
            await session.commit()
        c, _ = _pg(srv, "Bo", 1, class_levels={"warrior": 5}, sex=Sex.MALE, hit_points_max=10, hit_points_current=10, bank_gold=7, class_id="warrior", race_id="human")
        c.safe_box = [_thing()]
        c.transfer_day, c.transfer_count = "2026-11-26", 3
        await c.save_to_db()
        loaded = await Character.fetch_by_name("Bo")
        assert loaded is not None
        return loaded

    loaded = asyncio.run(go())
    assert [o.vnum for o in loaded.safe_box or []] == [7] and (loaded.transfer_day, loaded.transfer_count, loaded.bank_gold) == ("2026-11-26", 3, 7)


# --- rendiconto e pago -----------------------------------------------------------------------------------------------------

def test_il_rendiconto_riassume_il_conto_gli_accrediti_e_la_cassetta(srv: Any) -> None:
    c, said = _pg(srv, bank_gold=1234, class_levels={"warrior": 5})
    c.safe_box = [_thing("spada")]
    c.transfer_day, c.transfer_count = banking.today(), 2
    asyncio.run(bank.statement(c))
    text = "\n".join(said)
    assert "commands.bank.statement.header" in text and "1234" in text and "200000" in text
    assert "statement.transfers" in text and " 2 5\n" in text and "la spada" in text and " 1 2\n" in text
    c.safe_box, c.level = None, 50
    c.class_levels = {"warrior": 50}
    said.clear()
    asyncio.run(bank.statement(c))
    assert any("no_cap" in s for s in said) and any("safebox.none" in s for s in said)
    srv.the_room.flags = []
    said.clear()
    asyncio.run(bank.statement(c))
    assert said[-1].startswith("commands.bank.errors.not_here")


def test_pago_a_un_mob_per_se_per_un_compagno_o_per_il_gruppo() -> None:
    from test_shop import player, world

    w, room, keeper = world()
    c, said = player(w, room, gold=100)
    mate, _ = player(w, room)
    mate.name = "Ugo"
    keeper.keywords = "oste"
    bank.pay(c, "oste", "30")
    assert (c.gold, keeper.gold) == (70, 1030) and "commands.bank.pay.self" in said[-1]
    bank.pay(c, "oste", "10", "ugo")
    assert "commands.bank.pay.no_payee" in said[-1] and c.gold == 70  # Ugo non e' del gruppo
    c.grouped = mate.grouped = True
    mate.following = c
    c.followers.append(mate)
    bank.pay(c, "oste", "10", "ugo")
    assert "commands.bank.pay.for" in said[-1] and c.gold == 60
    bank.pay(c, "oste", "10", "gruppo")
    assert "commands.bank.pay.group" in said[-1] and "Ugo" in said[-1] and c.gold == 50
    bank.pay(c, "oste", "500")
    assert "commands.bank.errors.not_enough" in said[-1] and c.gold == 50
    bank.pay(c, "oste")
    assert "commands.bank.pay.usage" in said[-1]
    bank.pay(c, "ugo", "5")  # un giocatore non e' un mob
    assert "commands.bank.pay.no_mob" in said[-1] and c.gold == 50


def test_d15_accredito_con_salvataggio_fallito_non_crea_monete(srv: Any, monkeypatch: Any) -> None:
    """Addebita e salva prima chi paga; se il salvataggio del beneficiario fallisce tutto torna com'era."""
    a, _ = _pg(srv, "Bo", 1, bank_gold=1_000)
    b, _ = _pg(srv, "Ugo", 1)
    b.bank_gold = 0

    async def boom(self: Any) -> None:
        if self is b:
            raise RuntimeError("DB giu'")

    monkeypatch.setattr(Character, "save_instance", boom)
    with pytest.raises(RuntimeError):
        asyncio.run(bank.credit(a, "500", "ugo"))
    assert (a.bank_gold, b.bank_gold) == (1_000, 0)


def test_accredito_offline_oltre_i_32_bit_rifiutato(srv: Any) -> None:
    """Dal livello 40 la banca non ha tetto, ma la colonna e' a 32 bit: l'accredito a un conto offline (scritto sulla riga, senza
    passare dal tetto di `Character`) che la supererebbe si rifiuta senza toccare nulla."""
    from pachimud.character.character import MAX_COUNTER

    a, said = _pg(srv, "Bo", 1, bank_gold=100_000)
    _row(srv, "Creso", account_id=2, levels={"warrior": 45}, bank_gold=MAX_COUNTER - 10)
    asyncio.run(bank.credit(a, "100000", "creso"))
    assert said[-1].startswith("commands.bank.credit.errors.receiver") and a.bank_gold == 100_000 and _balance(srv, "Creso") == MAX_COUNTER - 10


@pytest.mark.parametrize("payee_online", [True, False])
def test_accredito_con_il_beneficiario_che_esce_o_entra_mentre_si_salva_chi_paga(srv: Any, monkeypatch: Any, payee_online: bool) -> None:
    """Il beneficiario esce (o entra) durante il salvataggio di chi paga: le monete vanno alla riga, o all'istanza viva."""
    a, _ = _pg(srv, "Bo", 1, bank_gold=1_000)
    _row(srv, "Ugo")
    ugo, _ = _pg(srv, "Ugo", 1, online=payee_online)
    ugo.bank_gold = 0

    async def move(self: Any) -> None:
        if self is a:
            if payee_online:
                srv.pcs.pop("Ugo", None)
            else:
                srv.pcs["Ugo"] = NS(character=ugo)

    monkeypatch.setattr(Character, "save_instance", move)
    asyncio.run(bank.credit(a, "500", "ugo"))
    assert (ugo.bank_gold, _balance(srv, "Ugo")) == ((0, 500) if payee_online else (500, 0))
