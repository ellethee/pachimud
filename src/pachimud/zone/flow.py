"""Stanze che muovono chi c'e' dentro: la corrente d'acqua e il teletrasporto.

Un giro a ogni pulse (`Ticker`): ogni stanza con `current` o `teleport` conta i suoi pulse e, quando sono passati, sposta
personaggi e oggetti a terra. I pulse sono quelli del server (15 pulse circa 4 secondi con `pulse_ms: 250`)."""

from __future__ import annotations

import logging
from random import randint
from typing import TYPE_CHECKING, Any

from pachimud.character.saving import is_immortal
from pachimud.zone.room.enums import DoorFlag, Direction, SectorType

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.zone.room.room import Room

log = logging.getLogger(__name__)

COUNTDOWN_STEP = 15
"""Ogni quanti pulse parla il conto alla rovescia."""


def _swept(ch: Creature, room: Room) -> bool:
    """La corrente trascina `ch`: non chi vola (se l'acqua non e' subacquea), combatte, e' in sella o e' un immortale."""
    if ch.fighting is not None or ch.mounted_on is not None or is_immortal(ch):
        return False
    return room.sector_type == SectorType.UNDERWATER or not ch.is_affected("FLYING")


def push_current(room: Room) -> None:
    """Una spinta della corrente di `room`: personaggi e oggetti a terra passano nella stanza della sua direzione (se l'uscita c'e'
    e non ha una porta chiusa)."""
    assert room.current is not None
    direction = Direction[room.current.direction]
    exit_ = room.exits.get(direction)
    target = exit_.target_room if exit_ is not None else None
    if exit_ is None or target is None or target.is_void or (exit_.door_flag != DoorFlag.NONE and not exit_.is_open):
        return
    for ch in [c for c in room.characters_present if _swept(c, room)]:
        if ch.room is room:  # chi e' in sella o seguace e' gia' partito con il suo gruppo
            ch.message(ch.t("flow.current", direction=ch.t(f"directions.{direction.name.lower()}")))
            ch.move_to_room(target.vnum, direction=direction.name.lower())
    for obj in list(room.objects_present):
        room.objects_present.remove(obj)
        target.objects_present.append(obj)


def teleport(room: Room) -> None:
    """Un teletrasporto di `room`: porta nella stanza di destinazione chi c'e' (mob compresi, salvo `no_mob`, e i loro seguaci
    anche con `no_mob`) e gli oggetti a terra (salvo `no_objects`)."""
    assert room.teleport is not None
    cfg = room.teleport
    dest = room.manager.get(cfg.room)
    if dest.is_void or dest is room:
        return
    movers = [c for c in room.characters_present if not (cfg.no_mob and c.is_mob and not (c.following is not None and not c.following.is_mob))]
    for ch in movers:
        if ch.room is not room:
            continue
        ch.running = not cfg.look  # type: ignore[attr-defined]  # `running` non mostra la stanza d'arrivo
        try:
            ch.move_to_room(dest.vnum)
        finally:
            ch.running = False  # type: ignore[attr-defined]
    if not cfg.no_objects:
        for obj in list(room.objects_present):
            room.objects_present.remove(obj)
            dest.objects_present.append(obj)


def _tick_teleport(room: Room) -> None:
    """Un pulse di una stanza teletrasporto: conta, avvisa con il conto alla rovescia e, scaduto il tempo, teletrasporta."""
    cfg = room.teleport
    assert cfg is not None
    if room.teleport_wait <= 0:
        room.teleport_wait = randint(1, cfg.time) if cfg.random_time else cfg.time
    room.teleport_age += 1
    left = room.teleport_wait - room.teleport_age
    if cfg.countdown and left > 0 and left % COUNTDOWN_STEP == 0 and left // COUNTDOWN_STEP <= cfg.countdown:
        room.echo("flow.countdown", count=left // COUNTDOWN_STEP)
    if left <= 0:
        room.teleport_age = room.teleport_wait = 0
        teleport(room)


def flow_tick(srv: Any) -> None:
    """Un pulse per tutte le stanze con corrente o teletrasporto; una stanza rotta viene loggata e non ferma le altre."""
    for room in list(srv.zone_manager.rooms.values()):
        if room.current is None and room.teleport is None:
            continue
        try:
            if room.current is not None:
                room.current_age += 1
                if room.current_age >= room.current.speed:
                    room.current_age = 0
                    push_current(room)
            if room.teleport is not None:
                _tick_teleport(room)
        except Exception:
            log.exception("flusso: errore nella stanza %s", room.vnum)
