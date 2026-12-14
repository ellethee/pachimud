"""Tipi dei parametri dei comandi risolti dall'injection (vedi `injection.py`).

Il comando riceve direttamente l'oggetto trovato; i parametri dei messaggi si ricavano con `get_param`."""

from typing import Annotated

from pachimud.character.creature import Creature
from pachimud.common.helpers.target import (
    DropGold,
    LookInside,
    LookMissing,
    TakeTarget,
    get_character_target,
    get_drop_target,
    get_exit_target,
    get_look_target,
    get_put_target,
    get_take_target,
)
from pachimud.object.object import Object
from pachimud.zone.room.room import Exit, RoomExtraDescription

from .injection import Arg, RequirePlayer

_CRITTER = ("common.no_critter_found",)
_OBJECT = ("common.no_object_found",)
_TARGET = ("commands.explore.look.errors.not_found",)
_EXIT = ("commands.movement.enter.errors.not_found",)

# Per `character`: il comando non parte se non e' un giocatore (mob).
WithPlayer = Annotated[Creature, RequirePlayer()]

Critter = Annotated[Creature, Arg(get_character_target, *_CRITTER)]
MultipleItem = Annotated[TakeTarget, Arg(get_take_target, "commands.actions.take.player.not_found", name_words=1)]
MultipleCarried = Annotated[TakeTarget | DropGold, Arg(get_drop_target, "commands.actions.drop.player.not_found")]  # dall'inventario (`drop`)
MultiPutCarries = Annotated[TakeTarget, Arg(get_put_target, *_OBJECT, name_words=1)]
Door = Annotated[Exit, Arg(get_exit_target, *_EXIT)]
Thing = Annotated[Creature | Object | Exit | RoomExtraDescription | LookInside | LookMissing, Arg(get_look_target, *_TARGET)]

# facoltativi: senza parola valgono `None` (usare con `= None`); una parola sconosciuta da' il messaggio d'errore
MaybeCritter = Annotated[Creature | None, Arg(get_character_target, *_CRITTER, optional=True)]
MaybeDoor = Annotated[Exit | None, Arg(get_exit_target, *_EXIT, optional=True)]
MaybeThing = Annotated[
    Creature | Object | Exit | RoomExtraDescription | LookInside | LookMissing | None, Arg(get_look_target, *_TARGET, optional=True)
]
