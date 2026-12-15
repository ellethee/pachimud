"""`expedition` (`spedizione`): `expedition <id>` lancia, `expedition join` si unisce, `expedition end` chiude, senza argomenti lo stato. Le regole stanno in `service.py`."""

from __future__ import annotations

from pachimud.api import command
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.extras.expedition import service

GROUP = "expedition"
GROUP_DESCRIPTION = "Spedizioni di clan"
P = f"commands.{GROUP}"


@command("expedition", aliases=("spedizione",), min_position=Position.RESTING)
def expedition(character: Creature, *words: str) -> None:
    """Spedizione di clan: `expedition <id>` la lancia (Cerchio di Comando), `expedition join` vi si unisce, `expedition end` la chiude (Cerchio di Comando); senza argomenti mostra lo stato.
    usage: expedition [<id> | join | end]
    """
    ch = character
    if not isinstance(ch, Character) or ch.player is None:
        return
    word = words[0].lower() if words else ""
    if not words:
        line = service.stats_line(ch)
        ch.message(ch.t(f"{P}.{line[0]}", **line[1]) if line else ch.t(f"{P}.none"))
    elif len(words) > 1:
        ch.message(ch.t(f"{P}.usage"))
    elif error := service.join(ch) if word == "join" else service.end(ch) if word == "end" else service.launch(ch, word):
        ch.message(ch.t(f"{P}.errors.{error}"))
