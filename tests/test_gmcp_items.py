"""GMCP degli oggetti: `Char.Items` (lista e differenze), `Char.Equipment`, i contenitori e `Shop.List`."""

from typing import Any

from fakes import NS as SimpleNamespace
from gmcp_helpers import make_player

from pachimud.object.enums import ObjectWearPosition as P
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import ArmorProto, ContainerProto, WeaponProto
from pachimud.server.gmcp import items, keyed
from pachimud.server.gmcp.ids import thing_id
from pachimud.server.gmcp.sync import sync


def _base(vnum: int, short: str, **kw: Any) -> dict[str, Any]:
    return dict(vnum=vnum, keywords=short.split()[-1], short_description=short, long_description="l", weight=3, **kw)


def sword() -> Object:
    return Object(WeaponProto(object_type="WEAPON", wear_flags=["TAKE", "WIELD"], dice_count=1, die_size=8, **_base(60, "una spada")))


def helmet() -> Object:
    return Object(ArmorProto(object_type="ARMOR", wear_flags=["TAKE", "HEAD"], armor_class=4, **_base(61, "un elmo", extra_flags=["MAGIC"])))


def bag(closed: bool = False) -> Object:
    flags: list[Any] = ["CLOSEABLE", "CLOSED"] if closed else []
    return Object(ContainerProto(object_type="CONTAINER", wear_flags=["TAKE"], container_flags=flags, **_base(62, "una borsa")))


def _prepared():
    """`(player, personaggio, messaggi inviati)` con i nomi dei testi senza catalogo."""
    player, ch, _ = make_player()
    player.language = None
    player.server.i18n = SimpleNamespace(t=lambda key, lang, **a: f"<{key}>")
    return player, ch, player.writer.sent


def test_diff_dice_cosa_e_nuovo_cosa_e_cambiato_cosa_e_sparito() -> None:
    old = {1: {"id": 1, "n": "a"}, 2: {"id": 2, "n": "b"}, 3: {"id": 3, "n": "c"}}
    new = {2: {"id": 2, "n": "b"}, 3: {"id": 3, "n": "C"}, 4: {"id": 4, "n": "d"}}
    assert keyed.diff(old, new) == ([{"id": 4, "n": "d"}], [{"id": 3, "n": "C"}], [{"id": 1, "n": "a"}])
    assert keyed.diff(new, new) == ([], [], [])


def test_un_oggetto_ha_la_forma_ire_piu_i_campi_nostri() -> None:
    player, ch, _ = _prepared()
    item = sword()
    data = items.item_payload(ch, item)
    assert data == {"id": thing_id(item), "name": "una spada", "attrib": "Wt", "vnum": 60, "type": "weapon", "wear": ["wield"],
                    "weight": 3, "flags": [], "condition": 100}
    assert items.item_payload(ch, item, worn=True)["attrib"] == "wWt"
    item.state["wear"] = 2  # due facce su otto perse
    assert items.item_payload(ch, item)["condition"] == 75
    armor = helmet()
    armor.overrides["armor_class"] = 2
    assert items.item_payload(ch, armor)["condition"] == 50 and items.item_payload(ch, armor)["wear"] == ["head"]
    box = bag()
    assert items.item_payload(ch, box)["attrib"] == "ct" and "condition" not in items.item_payload(ch, box)


def test_l_id_e_stabile_e_diverso_per_ogni_oggetto() -> None:
    a, b = sword(), sword()
    assert thing_id(a) == thing_id(a) != thing_id(b)


def test_l_inventario_parte_intero_poi_solo_le_differenze() -> None:
    player, ch, sent = _prepared()
    sync(player)
    assert sent == []  # il client non ha chiesto `Char.Items`
    player.gmcp_supports = {"char.items"}
    one = sword()
    ch.inventory.append(one)
    sync(player)
    assert [n for n, _ in sent] == ["Char.Items.List", "Char.Items.List"]
    assert sent[0][1] == {"location": "inv", "items": [items.item_payload(ch, one)]}
    assert sent[1][1] == {"location": "room", "items": []}
    sent.clear()
    sync(player)
    assert sent == []  # niente e' cambiato
    two = helmet()
    ch.inventory.append(two)
    sync(player)
    assert sent == [("Char.Items.Add", {"location": "inv", "item": items.item_payload(ch, two)})]
    sent.clear()
    one.state["wear"] = 4
    ch.inventory.remove(two)
    sync(player)
    assert [n for n, _ in sent] == ["Char.Items.Update", "Char.Items.Remove"]
    assert sent[1][1]["item"]["id"] == thing_id(two)


def test_gli_oggetti_a_terra_sono_location_room() -> None:
    player, ch, sent = _prepared()
    player.gmcp_supports = {"char.items"}
    ch.room.objects_present.append(sword())
    sync(player)
    assert [(n, d["location"], len(d["items"])) for n, d in sent] == [("Char.Items.List", "inv", 0), ("Char.Items.List", "room", 1)]


def test_la_richiesta_del_client_rimanda_la_lista_anche_senza_supports() -> None:
    from pachimud.server.gmcp import gmcp_router
    import asyncio

    player, ch, sent = _prepared()
    ch.inventory.append(sword())
    assert asyncio.run(gmcp_router.dispatch("Char.Items.Inv", None, player))
    assert [(n, d["location"]) for n, d in sent] == [("Char.Items.List", "inv")]
    sent.clear()
    assert asyncio.run(gmcp_router.dispatch("Char.Items.Inv", None, player))  # di nuovo: la lista intera, non la differenza
    assert [n for n, _ in sent] == ["Char.Items.List"]


def test_il_contenuto_di_un_contenitore_si_chiede_con_il_suo_id() -> None:
    from pachimud.server.gmcp import gmcp_router
    import asyncio

    player, ch, sent = _prepared()
    box, closed = bag(), bag(closed=True)
    box.contents.append(sword())
    closed.contents.append(sword())
    ch.inventory.extend([box, closed])
    assert asyncio.run(gmcp_router.dispatch("Char.Items.Contents", thing_id(box), player))
    assert [(n, d["location"], len(d["items"])) for n, d in sent] == [("Char.Items.List", f"rep{thing_id(box)}", 1)]
    sent.clear()
    asyncio.run(gmcp_router.dispatch("Char.Items.Contents", str(thing_id(closed)), player))
    asyncio.run(gmcp_router.dispatch("Char.Items.Contents", 987654, player))
    assert sent == []  # chiuso, o un id che non c'e': niente


def test_l_equipaggiamento_ha_tutti_gli_slot_e_manda_solo_quello_cambiato() -> None:
    player, ch, sent = _prepared()
    player.gmcp_supports = {"char.equipment"}
    one = sword()
    ch.equipped[P.WIELD] = one
    sync(player)
    [(name, data)] = sent
    assert name == "Char.Equipment.List" and [s["slot"] for s in data["slots"]][:3] == ["light", "finger_r", "finger_l"]
    by_slot = {s["slot"]: s for s in data["slots"]}
    assert by_slot["wield"] == {"slot": "wield", "name": "<gmcp.slot.wield>", "item": items.item_payload(ch, one, worn=True)}
    assert by_slot["head"]["item"] is None and len(data["slots"]) == len(by_slot)
    sent.clear()
    sync(player)
    assert sent == []
    cap = helmet()
    ch.equipped[P.HEAD] = cap
    sync(player)
    assert sent == [("Char.Equipment.Update", {"slot": "head", "name": "<gmcp.slot.head>", "item": items.item_payload(ch, cap, worn=True)})]
    sent.clear()
    del ch.equipped[P.HEAD]
    sync(player)
    assert sent == [("Char.Equipment.Update", {"slot": "head", "name": "<gmcp.slot.head>", "item": None})]


def test_chi_smette_di_chiedere_le_liste_le_riceve_di_nuovo_intere() -> None:
    player, ch, sent = _prepared()
    player.gmcp_supports = {"char.items"}
    ch.inventory.append(sword())
    sync(player)
    assert "Char.Items:inv" in player.gmcp_sent
    player.gmcp_supports = set()
    sync(player)
    assert not any(k.startswith("Char.Items") for k in player.gmcp_sent)
    sent.clear()
    player.gmcp_supports = {"char.items"}
    sync(player)
    assert [n for n, _ in sent] == ["Char.Items.List", "Char.Items.List"]


def test_shop_list_ha_il_negoziante_e_il_prezzo_di_ogni_merce() -> None:
    player, ch, _ = _prepared()
    item = sword()
    data = items.shop_list(SimpleNamespace(name="Oste"), ch, [(item, 110)])
    assert data == {"keeper": {"name": "Oste"}, "items": [{**items.item_payload(ch, item), "price": 110}]}
