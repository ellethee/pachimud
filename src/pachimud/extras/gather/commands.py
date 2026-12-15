"""`gather` (`raccogli`): cerca una materia prima nel giacimento della stanza. Le regole stanno in `service.py`."""

from __future__ import annotations

from pachimud.api import command
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.extras.gather import service

GROUP = "gather"
GROUP_DESCRIPTION = "Raccolta"
P = f"commands.{GROUP}"


@command("gather", aliases=("raccogli",), min_position=Position.STANDING, waits=True)
def gather(character: Creature) -> None:
    """Raccogli erbe, minerali o legname nel giacimento della stanza (serve un terreno o una stanza adatti).
    usage: gather
    """
    ch = character
    if not isinstance(ch, Character) or ch.srv is None:
        return
    outcome, thing = service.gather(ch, ch.srv.zone_manager)
    if outcome == "found":
        ch.message(ch.t(f"{P}.found", object=thing.short_description))
    else:
        ch.message(ch.t(f"{P}.{outcome}", **({"object": thing.short_description} if thing else {})))
