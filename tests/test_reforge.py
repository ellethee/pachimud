"""Riforgiatura del mastro fabbro (`extras/invasion/smith.py::reforge`) e obiettivo ASSISTENTE FABBRO alla raccolta di un oggetto riforgiato."""

from typing import Any

from pachimud import objectives
from pachimud.command import actions_objects
from pachimud.command.registry import COMMANDS

from test_extra_invasion import extension, gear, iw, smith_room  # noqa: F401 - fixture
from test_mob_alive import mob, player, world  # noqa: F401 - fixture


def test_reforge_rules_and_cost(iw: Any) -> None:
    hero = smith_room(iw)
    armor, sword_, low = gear("armor", min_level=11), gear("weapon", min_level=11), gear("armor", min_level=10)
    hero.gold = 5000
    hero.inventory += [armor, sword_, low]
    COMMANDS["reforge"](hero, "pezzo")
    assert hero.said[-1] == "commands.invasion.reforge.ok" and armor.armor_class == 12 and armor.is_reforged and hero.gold < 5000
    gold = hero.gold
    COMMANDS["riforgia"](hero, "pezzo")  # il primo "pezzo" e' gia' riforgiato
    assert hero.said[-1] == "commands.invasion.reforge.already" and hero.gold == gold
    hero.inventory.remove(armor)
    COMMANDS["reforge"](hero, "pezzo")  # ora e' il secondo pezzo, la spada: dado 1d9
    assert hero.said[-1] == "commands.invasion.reforge.ok" and sword_.weapon_dice == (1, 9)
    hero.inventory.remove(sword_)
    COMMANDS["reforge"](hero, "pezzo")
    assert hero.said[-1] == "commands.invasion.reforge.too_low" and not low.is_reforged


def test_reforge_needs_money(iw: Any) -> None:
    hero = smith_room(iw)
    hero.gold = 1
    item = gear("armor", min_level=11)
    hero.inventory.append(item)
    COMMANDS["reforge"](hero, "pezzo")
    assert hero.said[-1] == "commands.invasion.reforge.no_money" and not item.is_reforged


def test_picking_up_a_reforged_object_counts_once(iw: Any, monkeypatch: Any) -> None:
    hero = player(iw, 1)
    added: list[str] = []
    monkeypatch.setattr(objectives, "add", lambda ch, counter, *a, **k: added.append(counter))
    hero.qrm = lambda **kw: None  # type: ignore[method-assign]
    plain, high, low = gear("armor", min_level=11), gear("armor", min_level=11), gear("armor", min_level=10)
    high.state["reforged"] = low.state["reforged"] = True
    for item in (plain, high, low):
        iw.rooms[1].objects_present.append(item)
        actions_objects._move_taken(hero, item, None, {})
    assert added == ["oggetti_riforgiati"]
    iw.rooms[1].objects_present.append(high)
    actions_objects._move_taken(hero, high, None, {})  # lo stesso oggetto: gia' contato
    assert added == ["oggetti_riforgiati"]


def test_a_reforged_armor_is_repaired_up_to_its_bonus(iw: Any) -> None:
    """Rovinata dopo la riforgiatura (CA 12 -> 10) l'armatura non e' piu' "a posto": il fabbro la ripara contando anche il bonus.
    L'armatura di prova deperisce del 10% a riparazione: 9 dopo la prima, piu' i 2 della riforgiatura, cioe' 11."""
    hero = smith_room(iw)
    armor = gear("armor", min_level=11)
    hero.gold = 5000
    hero.inventory.append(armor)
    COMMANDS["reforge"](hero, "pezzo")
    assert armor.armor_class == 12
    from pachimud.extras.invasion import smith

    assert smith.quote(hero, armor)[0] == "nothing"  # riforgiata e intatta
    armor.overrides["armor_class"] = 10  # colpita da una trappola acida
    outcome, points, _ = smith.quote(hero, armor)
    assert (outcome, points) == ("ok", 1)
    assert smith.repair(hero, armor)[0] == "ok" and armor.armor_class == 11
