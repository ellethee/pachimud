"""Cavalcare."""

from __future__ import annotations

from random import randint
from typing import TYPE_CHECKING

from pachimud.character.creature import has_skills
from pachimud.character.enums import Position
from pachimud.character.race.enums import FormFlags
from pachimud.character.saving import max_level

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

def is_rideable(horse: Creature) -> bool:
    """Un mob di una razza cavalcabile (o segnato `is_rideable`); un giocatore mai."""
    race = horse.race_def
    return horse.is_mob and (horse.is_rideable or (race is not None and race.rideable))


def is_humanoid(ch: Creature) -> bool:
    """La forma della razza ha `HUMANOID` (senza razza vale come umano)."""
    race = ch.race_def
    if race is None:
        return True
    form = getattr(race, "form", None) or 0
    if isinstance(form, int):
        return form & FormFlags.HUMANOID == FormFlags.HUMANOID
    return "HUMANOID" in {f.upper() for f in form}


def _ride(ch: Creature) -> int:
    return min(100, getattr(ch, "skill_percentages", {}).get("ride", 0))


def mount_ego_check(ch: Creature, horse: Creature) -> int:
    """Piu' e' alto, piu' la cavalcatura si ribella (oltre 5 attacca, da 0 a 5 si scansa)."""
    if (race := horse.race_def) is not None and race.dragon:
        drag = max_level(horse) * 2 + (max_level(horse) if "AGGRESSIVE" in {f.upper() for f in getattr(horse, "flags", ())} else 0)
        ride = _ride(ch) // 10 + max_level(ch) // 2
        align = abs(ch.alignment - horse.alignment) // 100 - 5
        drag += align
        drag = drag - horse.hit_points_max // horse.hit_points_current if horse.hit_points_current > 0 else 0
        ride = ride - ch.hit_points_max // ch.hit_points_current if ch.hit_points_current > 0 else 0
        return drag + randint(1, 10) - (ride + randint(1, 10))
    drag = max_level(horse)
    if drag > 15:
        drag *= 2
    return drag + randint(1, 5) - (_ride(ch) // 10 + max_level(ch) + randint(1, 10))


def ride_check(ch: Creature, mod: int) -> bool:
    """Riesce a restare in sella? Chi sbaglia puo' imparare dall'errore (+2 fino al 90%). shortcut: niente
    la magia `dragon ride` (non c'e')."""
    learned = _ride(ch)
    if randint(1, 90) > learned + mod:
        if randint(1, max(1, 91 - mod)) > learned // 2 and learned < 90 and has_skills(ch):
            ch.message(ch.t("commands.movement.mount.player.learn"))
            ch.skill_percentages["ride"] = learned + 2
        return False
    return True


def dismount(rider: Creature, horse: Creature, position: Position = Position.STANDING) -> None:
    """`Dismount`: scioglie il legame e mette il cavaliere in `position`."""
    rider.mounted_on = None
    horse.ridden_by = None
    rider.position = position


def fall_off(rider: Creature, horse: Creature) -> None:
    """Cade di sella e resta seduto."""
    rider.qrm(to_me="commands.movement.mount.player.fall", to_target=(horse, "commands.movement.mount.target.fall"),
              to_room="commands.movement.mount.room.fall")
    dismount(rider, horse, Position.SITTING)
