"""Locanda: `offer`, `rent`, il conto al rientro e `forcerent`."""

from datetime import UTC, datetime, timedelta
from typing import Any

from pachimud.character import rent
from pachimud.config.balance import balance
from pachimud.object.object import Object, make_money
from pachimud.object.schema.loader_object import GenericProto

from test_equipment import base, pg


def item(vnum: int = 1, cost_per_day: int = 10, cost: int = 100, **kw: Any) -> Object:
    return Object(GenericProto(vnum=vnum, object_type="TRASH", rent=cost_per_day, cost=cost, **base(**kw)))


def test_il_conto_e_il_minimo_piu_l_affitto_degli_oggetti(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, _ = pg(world, room, gold=1000)
    c.inventory.extend([item(1, 10), item(2, 25)])
    offer = rent.evaluate(c)
    assert offer.ok and offer.cost == balance.rent.min_cost + 35 and offer.carried == 2 and offer.limited == 0


def test_la_locanda_non_tiene_monete_cadaveri_ne_oggetti_a_costo_negativo(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, _ = pg(world, room, gold=1000)
    c.inventory.append(make_money(5, "5 monete"))
    offer = rent.evaluate(c)
    assert not offer.ok and offer.failure == "refused"
    c.inventory = [item(1, -1, short="un maledetto")]
    assert rent.evaluate(c).failure == "refused"
    c.inventory = []
    assert rent.evaluate(c).failure == "nothing"


def test_oggetti_rari_tetto_per_livello_e_contenuti(fake_world: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(rent, "ego_clash", lambda ch, obj, bonus=0: 0)  # qui conta solo il tetto, non l'ego
    world, room, _ = fake_world
    c, _ = pg(world, room, gold=10**6, class_levels={"warrior": 5})
    bag = Object(GenericProto(vnum=9, object_type="TRASH", cost=20000, **base()))
    bag.contents.append(item(2, 0, cost=25000))
    c.inventory.append(bag)
    assert rent.count_limited(bag) == 2 and balance.max_rare_items(5) == 2 and rent.evaluate(c).ok
    c.inventory.append(item(3, 0, cost=20000))
    offer = rent.evaluate(c)
    assert not offer.ok and offer.failure == "limited" and offer.cap == 2
    assert (balance.max_rare_items(10), balance.max_rare_items(11), balance.max_rare_items(45), balance.max_rare_items(60)) == (2, 5, 17, 18)


def test_senza_soldi_non_si_paga_salvo_gli_immortali_col_receptionist(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, _ = pg(world, room, gold=50)
    c.inventory.append(item())
    assert rent.evaluate(c).failure == "poor"
    god, _ = pg(world, room, gold=0, class_levels={"warrior": 55})
    god.inventory.append(item())
    assert rent.evaluate(god).ok and rent.evaluate(god).cost == 0
    assert rent.evaluate(god, receptionist=False).failure == "poor"


def test_il_rientro_addebita_i_giorni_e_vende_la_roba_se_mancano_i_soldi(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, _ = pg(world, room, gold=300)
    c.inventory.append(item())
    now = datetime.now(UTC)
    rent.start(c, rent.evaluate(c), now - timedelta(days=2))
    assert c.rent_cost == 110
    messages = rent.apply_on_login(c, now)
    assert messages == [("commands.reception.bill", {"amount": 220})] and c.gold == 80 and c.inventory and c.rented_at is None
    rent.start(c, rent.evaluate(c, receptionist=False) if False else rent.RentOffer(cost=1000), now - timedelta(days=1))
    messages = rent.apply_on_login(c, now)
    assert messages[-1][0] == "commands.reception.sold" and c.gold == 0 and not c.inventory


def test_un_quit_senza_rent_non_costa_nulla(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, _ = pg(world, room, gold=300)
    assert rent.apply_on_login(c) == [] and c.gold == 300


def test_dopo_12_ore_si_e_in_forma_e_dopo_24_senza_effetti(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, _ = pg(world, room, gold=10**6)
    now = datetime.now(UTC)
    c.hit_points_current = 1
    c.affects["BLIND"] = 5
    rent.start(c, rent.RentOffer(cost=0), now - timedelta(hours=13))
    rent.apply_on_login(c, now)
    assert c.hit_points_current == c.hit_points_max and "BLIND" in c.affects
    c.hit_points_current = 1
    rent.start(c, rent.RentOffer(cost=0), now - timedelta(hours=25))
    rent.apply_on_login(c, now)
    assert not c.affects and c.hit_points_current == c.hit_points_max


def test_offer_e_rent_con_il_receptionist(fake_world: Any, monkeypatch: Any) -> None:
    from fakes import NS

    from pachimud.command.reception import offer_cmd, rent_cmd
    from pachimud.character.enums import Position

    monkeypatch.setattr("pachimud.command.reception.can_see", lambda viewer, target: True)
    world, room, _ = fake_world
    c, said = pg(world, room, gold=500)
    c.player.tell = lambda *lines: said.extend(lines)
    closed: list[bool] = []
    c.player.writer = NS(close=lambda: closed.append(True))
    c.player.goodbye = lambda reason: None
    c.inventory.append(item(short="una cosa"))
    offer_cmd(c)
    assert said == ["commands.reception.errors.not_here"] and c.rented_at is None  # niente receptionist
    room.characters_present.append(NS(receptionist=True, short_description="Giulietta", position=Position.STANDING, room=room, hidden=False))
    rent_cmd(c)
    assert c.rented_at is not None and c.rent_cost == 110 and closed == [True] and c.player.quitting
