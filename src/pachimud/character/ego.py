"""Scontro di ego fra personaggio e oggetto: un oggetto costoso e potente non si da' a chi e' troppo debole per portarlo."""

from __future__ import annotations

from random import randint
from typing import TYPE_CHECKING

from pachimud.character.creature import is_player
from pachimud.character.equipment import flags
from pachimud.character.leveling import number_of_classes
from pachimud.character.saving import max_level

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object

MIN_COST_ITEM_EGO = 10000
"""Costo minimo (`MIN_COST_ITEM_EGO`) sotto il quale un oggetto non ha ego."""
IMPLEMENTOR = 59
_NO_EGO_TYPES = {"KEY", "SCROLL", "POTION", "TREASURE", "MONEY"}


def ego_clash(ch: Creature, item: Object, bonus: int = 0) -> int:
    """Positivo se l'ego di `ch` regge quello di `item`. Un mob ha ego
    10000 (nessun scontro); chiavi, pergamene, pozioni, tesori e monete non ne hanno."""
    obj_ego = item.cost
    if item.proto.object_type in _NO_EGO_TYPES or not (obj_ego >= MIN_COST_ITEM_EGO or obj_ego < 0):
        return 1 if item.proto.object_type not in _NO_EGO_TYPES else 0
    obj_ego = (50000 if obj_ego < 0 else obj_ego) // 500
    extra = flags(item, extra=True)
    if ("ANTI_GOOD" in extra or "ANTI_EVIL" in extra) and -350 < ch.alignment < 350:  # solo i neutrali
        obj_ego += obj_ego // 4
    if not is_player(ch):
        p_ego = 10000
    else:
        p_ego = max_level(ch) + number_of_classes(ch)
        if p_ego > 40:
            p_ego = 588 + (p_ego - 40) * 2
        elif p_ego > 30:
            p_ego *= p_ego - 29
        elif p_ego > 20:
            p_ego += p_ego - 20
    tmp = max(0, p_ego * ((ch.intelligence + ch.wisdom) // 2 - 12) // 10)
    if p_ego > 20 and tmp > 0:
        tmp = tmp * ch.hit_points_current // max(1, ch.hit_points_max)
    return p_ego + tmp + bonus - obj_ego - randint(0, 2)


def refuses_gift(victim: Creature, item: Object) -> bool:
    """`victim` ha paura a prendere `item` (scontro di ego sotto -10, salvo gli implementor)."""
    return ego_clash(victim, item) < -10 and max_level(victim) < IMPLEMENTOR
