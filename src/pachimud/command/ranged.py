"""Armi da lancio: `load` (`notch`), `fire` (`shoot`) e `throw`."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.zone.room.flag_helpers import room_has_flag
from pachimud.character import equipment as eq
from pachimud.character.creature import Creature
from pachimud.common.helpers.target import get_carried_target
from pachimud.fight import ranged
from pachimud.fight.combat import can_fight, check_peaceful, set_wait, violence_pulses
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.zone.room.enums import SectorType

from .registry import command
from pachimud.trigger import engine

if TYPE_CHECKING:
    from pachimud.object.object import Object

GROUP = "fight"
GROUP_DESCRIPTION = "Combattimento"


def _fire_weapon(ch: Creature):  # noqa: ANN202
    """L'arma da lancio impugnata (`FIREWEAPON`), o `None`."""
    weapon = ch.equipped.get(P.WIELD)
    return weapon if weapon is not None and weapon.proto.object_type == "FIREWEAPON" else None


@command("load")
def load_cmd(character: Creature, *words: str) -> None:
    """Incocca un proiettile (freccia, dardo) nell'arma da lancio che impugni."""
    ch = character
    weapon = _fire_weapon(ch)
    lines: list[str] = []
    if weapon is None:
        ch.message(ch.t("fight.ranged.load.no_weapon"))
        return
    if (ch.strength or 12) < getattr(weapon.proto, "strength", 0):
        ch.message(ch.t("fight.ranged.load.too_weak"))
        return
    loaded = ch.equipped.get(P.LOADED)
    if loaded is not None:
        if not ch.can_carry_number(loaded):
            ch.message(ch.t("fight.ranged.load.hands_full"))
            return
        eq.unequip(ch, P.LOADED)
        ch.inventory.append(loaded)
        lines.append(ch.t("fight.ranged.load.unload", obj=loaded.short_description))
        ch.room.echo("fight.ranged.load.unload_room", exclude=[ch], player=ch.name, obj=loaded.short_description)
    if not words:
        ch.tell(*lines, ch.t("fight.ranged.load.which"))
        return
    missile = get_carried_target(ch, words[0])
    if missile is None:
        ch.tell(*lines, ch.t("fight.ranged.load.none"))
    elif missile.proto.object_type != "MISSILE":
        ch.tell(*lines, ch.t("fight.ranged.load.not_missile", obj=missile.short_description))
    elif getattr(missile.proto, "ammo_type", 0) != getattr(weapon.proto, "ammo_type", 0):
        ch.tell(*lines, ch.t("fight.ranged.load.mismatch", obj=missile.short_description))
    else:
        ch.inventory.remove(missile)
        ch.equipped[P.LOADED] = missile
        eq.apply_item(ch, P.LOADED, missile)
        ch.tell(*lines, ch.t("fight.ranged.load.loaded", obj=missile.short_description))
        ch.room.echo("fight.ranged.load.loaded_room", exclude=[ch], player=ch.name, obj=missile.short_description)
        set_wait(ch, violence_pulses(ch) * 3)


@command("fire")
def fire_cmd(character: Creature, *words: str) -> None:
    """Spara il proiettile caricato nell'arma da lancio: `fire [<direzione> at] <bersaglio>`. In una direzione colpisce
    chi e' in linea retta per le stanze vicine. Si puo' anche in combattimento, ma
    non da addormentati."""
    _fire(character, words)


@command("shoot")
def shoot_cmd(character: Creature, *words: str) -> None:
    """Come `fire`, ma solo in piedi e non in combattimento."""
    _fire(character, words)


def _fire(ch: Creature, words: tuple[str, ...]) -> None:
    """Spara con l'arma da lancio impugnata verso il bersaglio indicato."""
    weapon = _fire_weapon(ch)
    if weapon is None:
        ch.message(ch.t("fight.ranged.fire.no_weapon"))
        return
    if not words:
        ch.message(ch.t("fight.ranged.fire.usage"))
        return
    found = ranged.find_linear(ch, words)  # vale anche `<direzione> at <nome>`
    if found is None:
        ch.message(ch.t("fight.ranged.fire.neither"))
    elif found.target is ch:
        ch.message(ch.t("fight.ranged.fire.self"))
    elif found.target is None:
        ch.message(ch.t("fight.ranged.fire.nobody"))
    elif check_peaceful(found.target, "fight.ranged.peaceful_target"):  # chi e' nella stanza pacifica se ne accorge
        ch.message(ch.t("fight.ranged.peaceful"))
    elif not can_fight(ch, found.target):
        ch.message(ch.t("fight.no_pk"))
    elif (missile := ch.equipped.get(P.LOADED)) is None:
        ch.message(ch.t("fight.ranged.fire.not_loaded", weapon=weapon.short_description))
    else:
        eq.unequip(ch, P.LOADED)
        ch.qrm(to_me="fight.ranged.fire.launch_you", to_room="fight.ranged.fire.launch_room",
               params={"obj": missile.short_description, "target": found.target.name})
        ranged.throw_weapon(missile, found.direction, found.target, ch)


@command("throw")
def throw_cmd(character: Creature, *words: str) -> None:
    """Lancia un oggetto con il flag `THROW`: `throw <oggetto> [<direzione> at] <bersaglio>`. Un'arma colpisce
    (il triplo del danno), qualunque altra cosa vola e atterra in una stanza lontana."""
    ch = character
    wield = ch.equipped.get(P.WIELD)
    if len(words) < 2:
        ch.message(ch.t("fight.ranged.throw.usage"))
    elif wield is not None and wield.weight > eq._wield_limit(ch):
        ch.message(ch.t("fight.ranged.throw.two_handed"))
    elif wield is not None and P.HOLD in ch.equipped:
        ch.message(ch.t("fight.ranged.throw.two_hands"))
    elif ch.room.sector_type == SectorType.UNDERWATER:
        ch.message(ch.t("fight.ranged.throw.underwater"))
    elif room_has_flag(ch.room, "NO_THROW"):  # `NON LANCIABILE`
        ch.message(ch.t("fight.ranged.throw.no_throw"))
    elif (item := get_carried_target(ch, words[0])) is None:
        ch.message(ch.t("fight.ranged.throw.nothing"))
    else:
        _throw(ch, item, ranged.find_linear(ch, words[1:]))


def _blocked_throw(ch: Creature, item: Object) -> bool:
    """Trigger `throw` dell'oggetto: vero se un `block` ferma il lancio."""

    return engine.fire_block(item, "throw", ch, item=item, room=ch.room, holder=ch)


def _throw(ch: Creature, item: Object, found: ranged.Linear | None) -> None:
    """Il lancio, dal momento in cui l'oggetto e il bersaglio sono stati trovati."""
    name = item.short_description
    if found is not None and found.target is ch:
        ch.message(ch.t("fight.ranged.throw.self", obj=name))
    elif found is None or found.target is None:
        ch.message(ch.t("fight.ranged.throw.nobody"))
    elif "THROW" not in eq.flags(item):
        ch.message(ch.t("fight.ranged.throw.cannot", obj=name))
    elif _blocked_throw(ch, item):
        return
    elif item.proto.object_type != "WEAPON":  # lancio "amichevole": l'oggetto vola e basta
        ch.inventory.remove(item)
        ch.qrm(to_me="fight.ranged.throw.friendly_you", to_room="fight.ranged.throw.friendly_room", params={"obj": name})
        ch.room.objects_present.append(item)
        if found.direction is not None:
            ranged.throw_object(item, found.direction, ch.room)
        set_wait(ch, violence_pulses(ch) + 2)
    elif check_peaceful(found.target, "fight.ranged.peaceful_target"):  # chi e' nella stanza pacifica se ne accorge
        ch.message(ch.t("fight.ranged.peaceful"))
    elif not can_fight(ch, found.target):
        ch.message(ch.t("fight.no_pk"))
    else:
        ch.inventory.remove(item)
        ch.qrm(to_me="fight.ranged.throw.launch_you", to_room="fight.ranged.throw.launch_room",
               params={"obj": name, "target": found.target.name})
        ranged.throw_weapon(item, found.direction, found.target, ch)
        set_wait(ch, violence_pulses(ch) + 2)
