"""Trasporti pubblici (manuale del giocatore 6.2.1): `route` (`percorso`) a bordo di un mezzo. Si sale con `enter` e si scende con `leave`
(`command/movement.py`, `command/misc.py`); le regole stanno in `transport/service.py` (`docs/trasporti.md`)."""

from pachimud.character.creature import Creature
from pachimud.transport import service

from .registry import command

GROUP = "transport"
GROUP_DESCRIPTION = "Trasporti pubblici"


@command("route")
def route(character: Creature, *_: str) -> None:
    """A bordo di una carrozza o di un battello mostra la linea, le fermate, dove ci si trova e il verso di marcia.
    usage: route
    """
    line = service.line_of_vehicle(character.srv, character.room.vnum)
    if line is None:
        character.message(character.t("commands.transport.route.errors.not_aboard"))
        return
    character.tell(*service.route_lines(character, line))
