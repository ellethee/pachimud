"""Le regole della raccolta: quale giacimento copre una stanza, la scorta con la sua rinascita, il tentativo di raccolta."""

from __future__ import annotations

import random
from time import monotonic
from typing import Any

from pachimud import objectives
from pachimud.extras.gather.schema import Deposit
from pachimud.object.object import Object

COUNTER = "raw_gathered"
"""Contatore dell'obiettivo MASTRO RICERCATORE: materie prime raccolte."""
STOCKS: dict[tuple[str, int], tuple[int, float]] = {}
"""(giacimento, stanza) -> (raccolte fatte, quando la scorta torna piena); la voce c'e' solo finche' il giacimento e' stato toccato."""


def catalog(manager: Any) -> dict[str, Deposit]:
    """I giacimenti caricati, in `ZoneManager.rooms.ext["gather"]`."""
    return manager.rooms.ext.setdefault("gather", {})


def deposit_for(manager: Any, room: Any) -> Deposit | None:
    """Il giacimento che copre `room`, per vnum o per tipo di terreno (il primo del catalogo vince); `None` se non ce n'e'."""
    sector = getattr(getattr(room, "sector_type", None), "name", None)
    return next((d for d in catalog(manager).values() if room.vnum in d.rooms or sector in d.sectors), None)


def left(dep: Deposit, vnum: int, now: float | None = None) -> int:
    """Quante raccolte restano nella stanza `vnum`: la scorta rinasce per intero quando e' passato il tempo di `respawn`."""
    now = monotonic() if now is None else now
    used, back = STOCKS.get((dep.id, vnum), (0, 0.0))
    if back and now >= back:
        STOCKS.pop((dep.id, vnum), None)
        return dep.stock
    return dep.stock - used


def _use(dep: Deposit, vnum: int, now: float) -> None:
    """Conta una raccolta riuscita; all'ultima parte il conto alla rovescia della rinascita."""
    used = STOCKS.get((dep.id, vnum), (0, 0.0))[0] + 1
    STOCKS[(dep.id, vnum)] = (used, now + dep.respawn if used >= dep.stock else 0.0)


def gather(ch: Any, manager: Any, rng: random.Random | None = None, now: float | None = None) -> tuple[str, Any]:
    """Un tentativo di raccolta di `ch` nella sua stanza. Ritorna (esito, dato): `none` (niente da raccogliere qui), `tired`
    (pochi punti movimento), `empty` (giacimento esaurito), `miss` (non trova niente), `heavy` (porta troppo, dato = oggetto),
    `found` (dato = oggetto). Costa movimento e attesa anche se non trova nulla; la scorta cala solo se trova."""
    rng = rng or random.Random()
    now = monotonic() if now is None else now
    room = ch.room
    if (dep := deposit_for(manager, room)) is None:
        return "none", None
    if ch.move_current < dep.move:
        return "tired", None
    if left(dep, room.vnum, now) <= 0:
        return "empty", None
    from pachimud.fight.combat import set_wait  # in funzione: rompe un ciclo di import

    ch.move_current -= dep.move
    set_wait(ch, dep.wait)
    if rng.randrange(100) >= dep.chance:
        return "miss", None
    pick = rng.choices(dep.yields, weights=[y.weight for y in dep.yields])[0]
    proto = ch.srv.object_manager.objects_protos[pick.vnum]
    obj = Object.from_proto(proto)
    obj.instance_id = ch.srv.object_manager.get_next_instance_id()
    if not ch.take(obj):
        return "heavy", obj
    _use(dep, room.vnum, now)
    objectives.add(ch, COUNTER)  # MASTRO RICERCATORE
    return "found", obj


