"""`deposit`, `withdraw` e `balance` (banca)."""

import asyncio
from typing import Any, cast

import pytest

from pachimud.character.character import Character
from pachimud.command import bank


def _pg(world: Any, room: Any, **kw: Any) -> tuple[Character, list[str]]:
    said: list[str] = []
    c = Character(srv=world, name="Bo", hit_points_current=10, hit_points_max=10, **kw,  # type: ignore[arg-type]
                  player=cast(Any, type("Pl", (), {"language": "en", "t": lambda s, k, **a: f"{k} {a['balance']}" if "balance" in a else k,
                                                   "send_message": said.append, "tell": lambda s, *lines: said.extend(lines)})()))
    c.room = room
    return c, said


@pytest.fixture(autouse=True)
def _no_db(monkeypatch: Any) -> None:
    async def noop(self: Any) -> None:
        return None

    monkeypatch.setattr(Character, "save_instance", noop)


def test_the_bank_works_only_in_a_bank_room(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, said = _pg(world, room, gold=500, class_levels={"warrior": 5})
    room.flags = []
    asyncio.run(bank.deposit(c, "100"))
    assert said[-1] == "commands.bank.errors.not_here" and c.gold == 500
    room.flags = ["BANK"]
    asyncio.run(bank.deposit(c, "100"))
    assert (c.gold, c.bank_gold) == (400, 100) and said[-1] == "commands.bank.balance.show 100"


def test_deposit_and_withdraw_checks(fake_world: Any) -> None:
    world, room, _ = fake_world
    room.flags = ["BANK"]
    c, said = _pg(world, room, gold=50, bank_gold=20, class_levels={"warrior": 5})
    asyncio.run(bank.deposit(c, "100"))
    assert said[-1] == "commands.bank.errors.not_enough"
    asyncio.run(bank.deposit(c, "0"))
    assert said[-1] == "commands.bank.errors.go_away"
    asyncio.run(bank.deposit(c, "abc"))  # un nome, non un numero: e' un oggetto per la cassetta, che non ha
    assert said[-1] == "commands.bank.errors.no_safebox"
    asyncio.run(bank.withdraw(c, "30"))
    assert said[-1] == "commands.bank.errors.not_enough_bank"
    asyncio.run(bank.withdraw(c, "20"))
    assert (c.gold, c.bank_gold) == (70, 0)


def test_the_bank_holds_40000_coins_per_level_until_level_40(fake_world: Any) -> None:
    world, room, _ = fake_world
    room.flags = ["BANK"]
    c, said = _pg(world, room, gold=10000, bank_gold=39000, class_levels={"warrior": 1})
    asyncio.run(bank.deposit(c, "2000"))
    assert said[-1] == "commands.bank.errors.regulations" and c.bank_gold == 39000
    c2, said2 = _pg(world, room, gold=0, bank_gold=90000, class_levels={"warrior": 1})
    asyncio.run(bank.balance(c2))
    assert (c2.bank_gold, c2.gold) == (40000, 50000)  # il resto torna in tasca
    c3, _ = _pg(world, room, gold=10**6, bank_gold=0, class_levels={"warrior": 40})
    asyncio.run(bank.deposit(c3, "1000000"))
    assert c3.bank_gold == 10**6


def test_monks_cannot_keep_wealth_before_level_40(fake_world: Any) -> None:
    world, room, _ = fake_world
    room.flags = ["BANK"]
    c, said = _pg(world, room, gold=100, class_levels={"monk": 10})
    asyncio.run(bank.deposit(c, "10"))
    assert said[-1] == "commands.bank.errors.monk" and c.bank_gold == 0


def test_deposit_and_withdraw_refuse_what_would_go_past_the_32_bit_cap(fake_world: Any) -> None:
    """Conto o borsa al tetto delle colonne a 32 bit (`MAX_COUNTER`): versamento e prelievo che lo supererebbero si rifiutano con un
    messaggio invece di tagliare il di piu' in silenzio; anche il saldo oltre il tetto di livello torna in tasca solo finche' ci sta."""
    from pachimud.character.character import MAX_COUNTER

    world, room, _ = fake_world
    room.flags = ["BANK"]
    c, said = _pg(world, room, gold=1000, bank_gold=MAX_COUNTER - 10, class_levels={"warrior": 45})
    asyncio.run(bank.deposit(c, "100"))
    assert said[-1] == "commands.bank.errors.bank_full" and (c.gold, c.bank_gold) == (1000, MAX_COUNTER - 10)
    c2, said2 = _pg(world, room, gold=MAX_COUNTER - 10, bank_gold=1000, class_levels={"warrior": 45})
    asyncio.run(bank.withdraw(c2, "100"))
    assert said2[-1] == "commands.bank.errors.purse_full" and (c2.gold, c2.bank_gold) == (MAX_COUNTER - 10, 1000)
    asyncio.run(bank.withdraw(c2, "10"))
    assert (c2.gold, c2.bank_gold) == (MAX_COUNTER, 990)
    c3, _ = _pg(world, room, gold=MAX_COUNTER - 5, bank_gold=40_100, class_levels={"warrior": 1})
    asyncio.run(bank.balance(c3))
    assert (c3.gold, c3.bank_gold) == (MAX_COUNTER, 40_095)  # 5 in tasca, il resto resta in banca invece di sparire
