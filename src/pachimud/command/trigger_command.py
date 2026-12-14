"""Aggancio dei trigger `command` dei mob: vedono ogni comando scritto da un giocatore nella loro stanza."""

from typing import TYPE_CHECKING

from .registry import CommandWithInfos, command_interceptor
from pachimud import spec
from pachimud.trigger import engine

if TYPE_CHECKING:
    from pachimud.character.creature import Creature


@command_interceptor
def mob_command_triggers(character: "Creature", func: CommandWithInfos, args: list[str]) -> bool:
    """Fa scattare i trigger `command` dei mob presenti; consuma il comando se uno ha `block: true`."""
    if character.is_mob or character.room is None:  # i comandi dei mob li guarda `execute_command`
        return False

    if spec.room_event(character.room, "command", who=character, name=func.name, args=args):  # `spec_proc` in ascolto
        return True
    return engine.command(character.room, character, func.name, args, tuple(func.aliases))
