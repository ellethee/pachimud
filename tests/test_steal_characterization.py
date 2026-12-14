"""Caratterizzazione di `steal_cmd` (oggetti, indossati, maledetti, troppo pesanti, scoperto, errori): messaggi ed effetti non devono cambiare."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from test_combat import mob

from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.command.thief_skills import steal_cmd
from pachimud.object.enums import ObjectWearPosition


def _scene(fake_world: Any, monkeypatch: pytest.MonkeyPatch, roll: int, victim_position: Position = Position.SLEEPING) -> tuple[Character, Any, list[str]]:
    """Un ladro (`steal` 100) e un orco nella stanza; `randint` fisso a `roll`. Ritorna anche i messaggi che il ladro riceve."""
    world, room, _ = fake_world
    thief = Character(srv=world, name="Ladro", dexterity=10, class_levels={"thief": 8}, level=8, skill_percentages={"steal": 100})  # type: ignore[arg-type]
    thief.room = room
    victim = mob(world, room, gold=500)
    victim.position = victim_position
    victim.name, victim.keywords = "un orco", "orco"
    seen: list[str] = []
    thief.t = lambda key, **kw: key  # type: ignore[method-assign]
    thief.message = seen.append  # type: ignore[method-assign]
    monkeypatch.setattr("pachimud.command.thief_skills.randint", lambda a, b: roll)
    return thief, victim, seen


def test_steal_item_ok(fake_world: Any, monkeypatch: pytest.MonkeyPatch, make_object: Callable[..., Any]) -> None:
    thief, victim, seen = _scene(fake_world, monkeypatch, 1)
    gem = make_object(keywords="gemma gem", weight=1)
    victim.inventory.append(gem)
    steal_cmd(thief, "gemma", "orco")
    assert gem in thief.inventory and gem not in victim.inventory and seen == ["skill:steal.player.got_it"]


def test_steal_item_missing_cursed_heavy(fake_world: Any, monkeypatch: pytest.MonkeyPatch, make_object: Callable[..., Any]) -> None:
    thief, victim, seen = _scene(fake_world, monkeypatch, 1)
    steal_cmd(thief, "gemma", "orco")
    cursed = make_object(keywords="anello", extra_flags=["NODROP"])
    victim.inventory.append(cursed)
    thief.wait_until = 0.0
    steal_cmd(thief, "anello", "orco")
    victim.inventory.clear()
    heavy = make_object(keywords="incudine", weight=100000)
    victim.inventory.append(heavy)
    thief.wait_until = 0.0
    steal_cmd(thief, "incudine", "orco")
    assert seen == ["skill:steal.errors.no_item", "skill:steal.errors.cursed", "skill:steal.errors.too_heavy"]
    assert not thief.inventory


def test_steal_worn_item(fake_world: Any, monkeypatch: pytest.MonkeyPatch, make_object: Callable[..., Any]) -> None:
    thief, victim, seen = _scene(fake_world, monkeypatch, 1)
    helm = make_object(keywords="elmo", short_description="un elmo")
    victim.equipped[ObjectWearPosition.HEAD] = helm
    victim.position = Position.STANDING
    steal_cmd(thief, "elmo", "orco")
    assert seen == ["skill:steal.errors.worn"] and not thief.inventory
    victim.position = Position.STUNNED
    thief.wait_until = 0.0
    steal_cmd(thief, "elmo", "orco")
    assert seen[-1] == "skill:steal.player.unequip" and helm in thief.inventory


def test_steal_caught(fake_world: Any, monkeypatch: pytest.MonkeyPatch, make_object: Callable[..., Any]) -> None:
    thief, victim, seen = _scene(fake_world, monkeypatch, 101, Position.STANDING)
    thief.skill_percentages["steal"] = 5
    gem = make_object(keywords="gemma", weight=1)
    victim.inventory.append(gem)
    steal_cmd(thief, "gemma", "orco")
    assert seen[0] == "skill:steal.player.fumbled" and gem in victim.inventory
    thief2, victim2, seen2 = _scene(fake_world, monkeypatch, 101, Position.STANDING)
    thief2.skill_percentages["steal"] = 5
    steal_cmd(thief2, "coins", "orco")
    assert seen2[0] == "skill:steal.player.oops" and thief2.gold == 0 and victim2.gold == 500


def test_steal_errors(fake_world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    thief, victim, seen = _scene(fake_world, monkeypatch, 1)
    steal_cmd(thief, "coins")
    steal_cmd(thief, "coins", "nessuno")
    steal_cmd(thief, "coins", "ladro")
    assert seen == ["skill:steal.errors.usage", "skill:steal.errors.usage", "skill:steal.errors.self"]
    victim.gold = 0
    thief.wait_until = 0.0
    steal_cmd(thief, "coins", "orco")
    assert seen[-1] == "skill:steal.player.no_gold"
    warrior = Character(srv=thief.srv, name="Guerriero", class_levels={"warrior": 8}, level=8)  # type: ignore[arg-type]
    warrior.t = lambda key, **kw: key  # type: ignore[method-assign]
    warrior.message = seen.append  # type: ignore[method-assign]
    steal_cmd(warrior, "coins", "orco")
    assert seen[-1] == "skill:steal.errors.not_thief"
