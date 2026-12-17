"""Il cadavere: un contenitore con tutto quello che la creatura aveva, che marcisce."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.equipment import unequip
from pachimud.character.saving import max_level
from pachimud.object.object import Object, make_corpse_object, make_money

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

PC_CORPSE_TICKS, NPC_CORPSE_TICKS = 10, 5
"""Tick di vita del cadavere di un giocatore e di un mob; poi il contenuto cade a terra."""


def make_corpse(victim: Creature) -> Object:
    """Mette nella stanza il cadavere di `victim` con l'inventario, l'equipaggiamento e l'oro (anche di un mob).
    shortcut: niente testa mozzata ne' polvere per i non morti."""
    corpse = make_corpse_object(victim.name, getattr(victim, "keywords", ""), NPC_CORPSE_TICKS if victim.is_mob else PC_CORPSE_TICKS)
    corpse.state["pc"] = not victim.is_mob  # per `riposo inviolato`
    corpse.state["race"], corpse.state["level"] = victim.race_id or "", max_level(victim)  # `affected[0]`/`[1]`: per `tan`
    corpse.state["kinds"] = list(race.kinds) if (race := victim.race_def) is not None else []
    corpse.contents.extend([*victim.equipped.values(), *victim.inventory])
    for pos in list(victim.equipped):
        unequip(victim, pos)
    victim.inventory.clear()
    if victim.gold > 0:
        corpse.contents.append(make_money(victim.gold))
        victim.gold = 0
    victim.room.objects_present.append(corpse)
    return corpse
