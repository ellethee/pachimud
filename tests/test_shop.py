"""Negozi: prezzi, orari, `list`, `buy`, `sell`, `value`, il negoziante che non si lascia attaccare, hook e caricamento."""

from fakes import NS, words_i18n
from typing import Any, cast

import pytest

from pachimud.character.ability_tables import load_ability_tables
from pachimud.character.character import Character
from pachimud.command.registry import COMMANDS, intercepted
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.mob.mob import Mob
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import ArmorProto, FoodProto, WeaponProto
from pachimud.shop import ShopProto, shop_handler
from pachimud.shop import keeper as shop


def base(**kw: Any) -> dict[str, Any]:
    return dict(keywords=kw.pop("keywords", "x"), short_description=kw.pop("short", "un oggetto"), long_description="l", **kw)


def bread() -> Object:
    return Object(FoodProto(vnum=50, object_type="FOOD", hours=4, cost=10, wear_flags=["TAKE"], weight=1, **base(keywords="pane", short="il pane")))


def sword(**kw: Any) -> Object:
    return Object(WeaponProto(vnum=60, object_type="WEAPON", cost=kw.pop("cost", 100), wear_flags=["TAKE", "WIELD"], weight=3, **base(keywords="spada", short="la spada", **kw)))


def world(hour: int = 12) -> tuple[Any, Any, Any]:
    """`(mondo, stanza, negoziante)`: un mondo finto con la stanza 7 e un negoziante che produce il pane e compra armi e armature."""
    room = NS(vnum=7, is_void=False, characters_present=[], objects_present=[], echo=lambda *a, **k: None)

    def enter(critter: Any, direction: Any = None) -> Any:
        critter.room = room
        return room

    room.enter = enter
    w = NS(room=lambda v: room, start_room=7, game_time=lambda: NS(hours=hour),
           object_manager=NS(get_new_instance=lambda vnum: bread() if vnum == 50 else sword()))
    w.ability_tables = load_ability_tables([PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS])
    w.i18n = words_i18n()
    keeper = Mob(srv=cast(Any, w), is_mob=True, name="Oste", keywords="oste", gold=1000, level=10,
                 shop=ShopProto(produces=[50], profit_buy=1.1, profit_sell=0.5, trades=["WEAPON", "ARMOR"], room=7))
    room.enter(keeper)
    return w, room, keeper


def player(w: Any, room: Any, **kw: Any) -> tuple[Character, list[str]]:
    said: list[str] = []
    c = Character(srv=w, name="Bo", strength=12, charisma=kw.pop("charisma", 8), gold=kw.pop("gold", 100), hit_points_current=10, hit_points_max=10,
                  player=cast(Any, type("Pl", (), {"language": "en", "t": lambda s, k, **a: f"{k} {a}", "send_message": said.append,
                                                  "tell": lambda s, *lines: said.extend(lines)})()), **kw)
    room.enter(c)
    return c, said


def test_i_prezzi_seguono_il_carisma() -> None:
    w, room, keeper = world()
    cheap, _ = player(w, room, charisma=18)
    plain, _ = player(w, room, charisma=8)
    rude, _ = player(w, room, charisma=2)
    s = cast(ShopProto, keeper.shop)
    assert [shop.buy_price(s, c, 100) for c in (plain, cheap, rude)] == [110, 80, 170]  # 110 - reaction/100 * costo
    assert [shop.sell_price(s, c, 100) for c in (plain, cheap, rude)] == [50, 80, -10]  # sotto zero: alla cassa si paga comunque almeno 0
    assert shop.buy_price(s, plain, 10, 3) == 33


@pytest.mark.parametrize("hour,expected", [(5, "not_yet"), (8, None), (12, None), (13, "break"), (15, None), (20, None), (21, "closed")])
def test_orari_di_apertura(hour: int, expected: str | None) -> None:
    assert shop.closed_reason(ShopProto(open1=6, close1=12, open2=14, close2=20), hour) == expected
    assert shop.closed_reason(ShopProto(), hour) is None  # 28: sempre aperto


def test_list_mostra_il_pane_e_il_prezzo() -> None:
    w, room, keeper = world()
    c, said = player(w, room)
    COMMANDS["list"](c)
    assert "commands.shop.list.header" in said[0] and "'price': 11" in said[1] and "'item': 'il pane'" in said[1]


def test_list_manda_shop_objs_al_client_italiano() -> None:
    w, room, keeper = world()
    c, _ = player(w, room)
    sent: list[tuple[str, Any]] = []
    c.player.gmcp_italian = True
    c.player.send_gmcp = lambda package, data=None, force=False: sent.append((package, data))  # type: ignore[attr-defined]
    COMMANDS["list"](c)
    assert sent == [("Shop.Objs", [{"oggetto": "il pane", "tipo": "CIBO", "posizione": -1}])]
    sent.clear()
    c.player.gmcp_italian = False
    COMMANDS["list"](c)
    assert sent == []


def test_comprare_piu_pezzi_di_un_oggetto_prodotto() -> None:
    w, room, keeper = world()
    c, said = player(w, room, gold=100)
    COMMANDS["buy"](c, "3*pane")
    assert [o.vnum for o in c.inventory] == [50, 50, 50] and c.gold == 100 - 33 and keeper.gold == 1033
    assert sum(1 for o in keeper.inventory if o.vnum == 50) == 1  # il pezzo in vetrina resta


def test_senza_soldi_non_si_compra() -> None:
    w, room, keeper = world()
    c, said = player(w, room, gold=5)
    COMMANDS["buy"](c, "pane")
    assert not c.inventory and c.gold == 5 and any("missing_cash2" in s for s in said)


def test_gli_oggetti_in_magazzino_si_comprano_uno_alla_volta() -> None:
    w, room, keeper = world()
    keeper.inventory.extend([sword(), sword()])
    c, said = player(w, room, gold=1000)
    COMMANDS["buy"](c, "3*spada")
    assert len(c.inventory) == 2 and not [o for o in keeper.inventory if o.vnum == 60] and any("sold_out" in s for s in said)
    assert c.gold == 1000 - 2 * 110


def test_vendere_paga_e_il_negoziante_si_tiene_l_oggetto() -> None:
    w, room, keeper = world()
    c, said = player(w, room, gold=0)
    c.inventory.append(sword())
    COMMANDS["sell"](c, "spada")
    assert c.gold == 50 and keeper.gold == 950 and not c.inventory and any(o.vnum == 60 for o in keeper.inventory)
    c.inventory.append(sword())  # una uguale: l'ha gia', la butta via
    COMMANDS["sell"](c, "spada")
    assert c.gold == 100 and sum(1 for o in keeper.inventory if o.vnum == 60) == 1


def test_un_oggetto_usurato_vale_meno() -> None:
    w, room, keeper = world()
    c, _ = player(w, room, gold=0)
    armor = Object(ArmorProto(vnum=70, object_type="ARMOR", cost=100, armor_class=3, wear_flags=["TAKE"], **base(keywords="elmo")))
    armor.overrides["armor_class"] = 1  # consumato a un terzo
    c.inventory.append(armor)
    COMMANDS["sell"](c, "elmo")
    assert c.gold == int(33 * 0.5) and armor.cost == 33


def test_cio_che_non_si_vende() -> None:
    w, room, keeper = world()
    c, said = player(w, room, gold=0)
    c.inventory.append(bread())  # il negoziante non compra cibo
    COMMANDS["sell"](c, "pane")
    assert c.gold == 0 and c.inventory and any("do_not_buy" in s for s in said)
    cursed = sword(extra_flags=["NODROP"])
    c.inventory.append(cursed)
    COMMANDS["sell"](c, "spada")
    assert cursed in c.inventory and any("no_drop" in s for s in said)
    keeper.gold = 10  # e se non ha i soldi per pagare
    plain = sword()
    c.inventory.append(plain)
    COMMANDS["sell"](c, "spada")
    assert c.gold == 0


def test_value_dice_quanto_paga() -> None:
    w, room, keeper = world()
    c, said = player(w, room)
    c.inventory.append(sword())
    COMMANDS["value"](c, "spada")
    assert "'coins': 50" in said[-1]


def test_negozio_chiuso_e_stanza_sbagliata() -> None:
    w, room, keeper = world(hour=3)
    keeper.shop = ShopProto(produces=[50], open1=6, close1=28)
    c, said = player(w, room)
    COMMANDS["buy"](c, "pane")
    assert not c.inventory and any("closed_not_yet" in s for s in said)
    w2, room2, keeper2 = world()
    keeper2.shop = ShopProto(produces=[50], room=999)
    c2, said2 = player(w2, room2)
    COMMANDS["buy"](c2, "pane")
    assert not c2.inventory and any("not_here" in s for s in said2)


def test_un_barbaro_non_compra_roba_magica() -> None:
    w, room, keeper = world()
    keeper.inventory.append(sword(extra_flags=["MAGIC"]))
    c, said = player(w, room, gold=1000, class_levels={"barbarian": 5})
    COMMANDS["buy"](c, "spada")
    assert not c.inventory and any("barbarian" in s for s in said)


def test_il_negoziante_non_si_lascia_attaccare_ne_fa_magie() -> None:
    w, room, keeper = world()
    c, said = player(w, room)
    assert intercepted(c, COMMANDS["kill"], ["oste"]) and any("attacked_warn" in s for s in said)
    assert not intercepted(c, COMMANDS["kill"], ["orco"])
    assert intercepted(c, COMMANDS["cast"], ["armor"]) and any("no_magic" in s for s in said)
    assert not intercepted(c, COMMANDS["list"], [])


def test_un_handler_decide_al_posto_del_negozio() -> None:
    calls: list[tuple[str, list[str]]] = []

    @shop_handler("speciale")
    def special(keeper: Any, ch: Any, action: str, words: list[str]) -> bool:
        calls.append((action, words))
        return action == "buy"

    w, room, keeper = world()
    keeper.shop = ShopProto(produces=[50], handler="speciale")
    c, _ = player(w, room)
    COMMANDS["buy"](c, "pane")
    COMMANDS["list"](c)
    assert calls == [("buy", ["pane"]), ("list", [])] and not c.inventory


def test_i_messaggi_del_negozio_sostituiscono_quelli_di_serie() -> None:
    w, room, keeper = world()
    keeper.shop = ShopProto(produces=[50], messages={"no_such_item1": {"en": "Nope, {player}."}})
    c, said = player(w, room)
    COMMANDS["buy"](c, "elmo")
    assert "Nope, Bo." in said[-1]


def test_il_campo_shop_si_legge_dal_yaml_e_valida_i_tipi() -> None:
    from pachimud.mob.schema.loader_mob import LoaderMob

    data = dict(vnum=1, keywords="a", short_description="s", long_description="l", detailed_description="d", level=1, thac0=20,
                armor_class=0, hp_dice="1d1+0", damage_dice="1d1+0")
    proto = LoaderMob.model_validate({**data, "shop": {"produces": [50], "trades": ["weapon"], "profit_buy": 1.2}})
    assert proto.shop and proto.shop.trades == ["WEAPON"]
    assert Mob.from_proto(proto).shop == proto.shop
    with pytest.raises(ValueError):
        LoaderMob.model_validate({**data, "shop": {"trades": ["SPADA"]}})
    with pytest.raises(ValueError):
        LoaderMob.model_validate({**data, "shop": {"messages": {"boh": {"en": "x"}}}})


def test_i_negozianti_di_ravnfjord_hanno_un_negozio_valido() -> None:
    """I cinque negozianti della zona di esempio hanno `shop:` con merce che esiste nella zona e la loro stanza esiste."""
    from pathlib import Path

    from pachimud.config.loader import load_yaml
    from pachimud.mob.schema.loader_mob import LoaderMobsFile
    from pachimud.object.schema.loader_object import LoaderObjectsFile

    zone = Path("definitions/zones/RavnFjord")
    mobs = {m.vnum: m for m in load_yaml(zone / "mobs.yaml", LoaderMobsFile).mobs}
    objects = {o.vnum for o in load_yaml(zone / "objects.yaml", LoaderObjectsFile).objects}
    rooms = {r["vnum"] for r in load_yaml(zone / "rooms.yaml", dict)["rooms"]}
    for vnum in (400001, 400003, 400007, 400010, 400011):
        sp = mobs[vnum].shop
        assert sp is not None and sp.produces and set(sp.produces) <= objects, vnum
        assert sp.room in rooms and sp.trades and sp.profit_buy > sp.profit_sell > 0, vnum


def test_la_locandiera_di_ravnfjord_e_un_receptionist_nella_locanda() -> None:
    """La locandiera 400008 ha `receptionist: true` e il suo reset la mette nella Locanda (400033), che esiste."""
    from pathlib import Path

    from pachimud.config.loader import load_yaml
    from pachimud.mob.schema.loader_mob import LoaderMobsFile

    zone = Path("definitions/zones/RavnFjord")
    mobs = {m.vnum: m for m in load_yaml(zone / "mobs.yaml", LoaderMobsFile).mobs}
    assert mobs[400008].receptionist
    resets = load_yaml(zone / "resets.yaml", dict)["resets"]["mobs"]
    assert any(r["mob_vnum"] == 400008 and r["room_vnum"] == 400033 for r in resets)
    rooms = {r["vnum"] for r in load_yaml(zone / "rooms.yaml", dict)["rooms"]}
    assert 400033 in rooms
