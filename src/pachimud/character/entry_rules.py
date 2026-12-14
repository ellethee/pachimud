"""Cosa succede a chi entra in una stanza (flag): `NO_FLY` toglie il volo, `STAY_IN_ZONE` fa sparire gli oggetti che
escono dalla loro zona."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.equipment import unequip
from pachimud.zone.room.flag_helpers import room_has_flag
from pachimud.character.saving import is_immortal
from pachimud.skill.effects import revert_affect

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object
    from pachimud.zone.room.room import Room


def home_zone(creature: Creature, obj: Object) -> object | None:
    """La zona a cui appartiene `obj` per il suo vnum (`None` se nessuna zona lo comprende)."""
    zones = getattr(getattr(creature.srv, "zone_manager", None), "zones", {})
    return next((z for z in zones.values() if z.bottom_vnum <= obj.vnum <= z.top_vnum), None)


def apply_entry_rules(creature: Creature, old: Room | None, room: Room) -> bool:
    """Dopo l'ingresso in `room`: in una stanza `DEATH` chi non e' immortale muore (ritorna `True`); in una `NO_FLY` si perde il volo (`NOVOLO`); un giocatore che passa a un'altra zona
    perde gli oggetti `STAY_IN_ZONE` (`RESTA IN ZONA`) che non sono di quella zona (quelli dentro i contenitori non si contano)."""

    if room_has_flag(room, "DEATH") and not is_immortal(creature):  # chi entra muore (non gli immortali)
        creature.die()
        return True
    if room_has_flag(room, "NO_FLY") and creature.affects.get("FLYING") is not None:

        revert_affect(creature, "FLYING")
        creature.affects.pop("FLYING", None)
        creature.message(creature.t("commands.movement.move.no_fly.lost"))
    if creature.is_mob or old is None or old.is_void or getattr(old, "zone", None) is getattr(room, "zone", None):
        return False
    for item in [*creature.inventory, *creature.equipped.values()]:
        if item.has_extra("STAY_IN_ZONE") and home_zone(creature, item) is not getattr(room, "zone", None):
            for pos, worn in list(creature.equipped.items()):
                if worn is item:
                    unequip(creature, pos)
            if item in creature.inventory:
                creature.inventory.remove(item)
            creature.message(creature.t("commands.movement.move.stay_zone.vanishes", object=item.short_description))
    return False
