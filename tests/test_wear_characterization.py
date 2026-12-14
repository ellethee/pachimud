"""Caratterizzazione di `equipment.wear`: ogni rifiuto di `wear()` (mani occupate, peso, slot pieni) e l'esito finale."""

from __future__ import annotations

from typing import Any

import pytest
from test_equipment import armor, base, pg, sword

from pachimud.character.equipment import wear
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import LightProto

PREFIX = "commands.actions.wear.errors."


def light(**kw: Any) -> Object:
    """Una luce da indossare (`LIGHT`) o da tenere in mano (`HOLD`)."""
    return Object(LightProto(vnum=30, object_type="LIGHT", wear_flags=["TAKE", "HOLD"], **base(keywords="torcia", **kw)))


def hold_weapon(weight: int) -> Object:
    """Un'arma che si puo' anche tenere in mano."""
    return sword(weight=weight, flags=("TAKE", "WIELD", "HOLD"), keywords="pugnale")


# (cosa ha addosso, oggetto, flag, rifiuto atteso o `ok` / `ok:<chiave>` per il messaggio di successo)
SCENARIOS: list[tuple[str, dict[P, Any], Any, str, str]] = [
    ("light-already", {P.LIGHT: lambda: light()}, lambda: light(), "LIGHT", "already_light"),
    ("light-two-handed", {P.WIELD: lambda: sword(weight=15)}, lambda: light(), "LIGHT", "two_handed_light"),
    ("light-two-hands", {P.WIELD: lambda: sword(weight=5), P.HOLD: lambda: light()}, lambda: light(), "LIGHT", "two_hands"),
    ("light-ok", {}, lambda: light(), "LIGHT", "ok:light"),
    ("cannot", {}, lambda: armor("HEAD"), "BODY", "cannot"),
    ("cannot-hold", {}, lambda: armor("HEAD"), "HOLD", "cannot_hold"),
    ("wield-already", {P.WIELD: lambda: sword(weight=5)}, lambda: sword(weight=5), "WIELD", "already_wield"),
    ("wield-hands-busy", {P.LIGHT: lambda: light(), P.HOLD: lambda: light()}, lambda: sword(weight=5), "WIELD", "hands_busy"),
    ("wield-too-weak", {}, lambda: sword(weight=40), "WIELD", "too_weak"),
    ("wield-too-heavy-one-hand", {P.SHIELD: lambda: armor("SHIELD")}, lambda: sword(weight=15), "WIELD", "too_heavy_one_hand"),
    ("wield-ok", {}, lambda: sword(weight=5), "WIELD", "ok:wield"),
    ("wield-two-handed-ok", {}, lambda: sword(weight=15), "WIELD", "ok:wield"),
    ("hold-already", {P.HOLD: lambda: light()}, lambda: light(), "HOLD", "already_hold"),
    ("hold-two-handed-busy", {P.WIELD: lambda: sword(weight=15)}, lambda: light(), "HOLD", "two_handed_busy"),
    ("hold-hands-full", {P.LIGHT: lambda: light(), P.WIELD: lambda: sword(weight=5)}, lambda: light(), "HOLD", "hands_full"),
    ("hold-shield-weapon", {P.SHIELD: lambda: armor("SHIELD")}, lambda: hold_weapon(3), "HOLD", "shield_weapon"),
    ("hold-weapon-too-heavy", {}, lambda: hold_weapon(8), "HOLD", "too_heavy_hold"),
    ("hold-too-heavy-with-wield", {P.WIELD: lambda: sword(weight=5)}, lambda: light(weight=20), "HOLD", "too_heavy_hold"),
    ("hold-ok", {}, lambda: light(), "HOLD", "ok:light"),
    ("hold-weapon-ok", {}, lambda: hold_weapon(3), "HOLD", "ok:hold"),
    ("shield-already", {P.SHIELD: lambda: armor("SHIELD")}, lambda: armor("SHIELD"), "SHIELD", "already_shield"),
    ("shield-two-handed", {P.WIELD: lambda: sword(weight=15)}, lambda: armor("SHIELD"), "SHIELD", "two_handed_shield"),
    ("shield-weapon", {P.HOLD: lambda: hold_weapon(3)}, lambda: armor("SHIELD"), "SHIELD", "shield_weapon"),
    ("shield-ok", {}, lambda: armor("SHIELD"), "SHIELD", "ok:shield"),
    ("slot-full", {P.BODY: lambda: armor("BODY")}, lambda: armor("BODY"), "BODY", "already_body"),
    ("slot-ok", {}, lambda: armor("BODY"), "BODY", "ok:body"),
    ("ring-second", {P.FINGER_L: lambda: armor("FINGER")}, lambda: armor("FINGER"), "FINGER", "ok:finger"),
]


@pytest.mark.parametrize("name,worn,make_item,flag,expected", SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_wear_scenarios(fake_world: Any, name: str, worn: dict[P, Any], make_item: Any, flag: str, expected: str) -> None:
    world, room, _ = fake_world
    c, said = pg(world, room, strength=12)  # wield_w(12) = 12
    for pos, make in worn.items():
        c.equipped[pos] = make()
    item = make_item()
    c.inventory.append(item)
    ok = wear(c, item, flag)
    if expected.startswith("ok:"):
        assert ok and item in c.equipped.values() and item not in c.inventory
        assert any(m == f"commands.actions.wear.player.{expected[3:]}" for m in said), said
    else:
        assert not ok and item in c.inventory
        assert said == [PREFIX + expected]


def test_wear_silent_all_does_not_speak(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, said = pg(world, room)
    item = armor("HEAD")
    c.inventory.append(item)
    assert not wear(c, item, "BODY", silent_all=True) and said == []
