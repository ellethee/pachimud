"""Le istanze dei labirinti: creazione da un modello, distruzione e pulizia di quelle abbandonate."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from random import Random
from time import monotonic
from typing import Any

from pachimud.extras.maze.build import STEPS, carve, farthest
from pachimud.extras.maze.schema import LoaderMaze
from pachimud.zone.room.enums import Direction, SectorType
from pachimud.zone.room.room import Exit, Room

log = logging.getLogger(__name__)

BASE = 900_000_000
"""Il primo vnum delle stanze generate: sopra qualunque zona; l'istanza `n` occupa `BASE + n * SPAN + y * 100 + x`."""
SPAN = 10_000
CHECK_EVERY = 60.0
"""Secondi fra un controllo delle istanze abbandonate e il successivo."""


@dataclass
class Instance:
    """Un labirinto vivo: le sue stanze, dove si esce e quanto e' che e' vuoto."""

    number: int
    model: LoaderMaze
    vnums: list[int]
    back: int
    """La stanza che l'ha generato: ci si torna dall'ingresso e ci si viene portati se l'istanza crolla."""
    entry: int
    finish: int
    """L'ultima cella, con l'uscita verso `model.exit_vnum` (o `back`)."""
    empty_since: float | None = None


@dataclass
class MazeState:
    """Lo stato dell'estensione, in `ZoneManager.rooms.ext["maze"]`."""

    models: dict[str, tuple[LoaderMaze, Any]] = field(default_factory=dict)
    """Modello -> (modello, zona che lo definisce)."""
    instances: dict[int, Instance] = field(default_factory=dict)
    counter: int = 0
    checked: float = 0.0


def state(manager: Any) -> MazeState:
    """Lo stato dei labirinti di un `ZoneManager` (creato al primo uso)."""
    return manager.rooms.ext.setdefault("maze", MazeState())


def of_model(st: MazeState, model: str) -> list[Instance]:
    """Le istanze vive di un modello."""
    return [i for i in st.instances.values() if i.model.id == model]


def _cell_vnum(number: int, x: int, y: int) -> int:
    return BASE + number * SPAN + y * 100 + x


def generate(srv: Any, model_id: str, origin: Any, rng: Random | None = None) -> Instance | None:
    """Crea un'istanza del modello `model_id` con l'ingresso che porta a `origin`; `None` se il modello non c'e' o ce ne sono gia' troppe."""
    manager = srv.zone_manager
    st = state(manager)
    if (found := st.models.get(model_id)) is None:
        log.warning("labirinto '%s': modello inesistente", model_id)
        return None
    model, zone = found
    if len(of_model(st, model_id)) >= model.max_instances:
        return None
    rng = rng or Random()
    st.counter += 1
    number = st.counter
    passages = carve(model.width, model.height, rng)
    start = (0, model.height - 1)
    end = farthest(passages, start)
    sector = SectorType[model.sector_type]
    rooms: dict[tuple[int, int], Room] = {}
    for (x, y) in passages:
        rooms[(x, y)] = Room(vnum=_cell_vnum(number, x, y), zone_id=zone.vnum, name=model.name, description=model.description, sector_type=sector,
                             flags=list(model.flags), zone=zone, manager=manager)
    for (x, y), directions in passages.items():
        room = rooms[(x, y)]
        for direction in directions:
            dx, dy = STEPS[direction]
            room.exits[direction] = Exit(direction=direction, target_vnum=rooms[(x + dx, y + dy)].vnum, room=room, is_open=True)
    rooms[start].exits[Direction.SOUTH] = Exit(direction=Direction.SOUTH, target_vnum=origin.vnum, room=rooms[start], is_open=True)
    way = next(d for d in STEPS if d not in rooms[end].exits)
    rooms[end].exits[way] = Exit(direction=way, target_vnum=model.exit_vnum if model.exit_vnum is not None else origin.vnum, room=rooms[end], is_open=True)
    for room in rooms.values():
        manager.rooms[room.vnum] = room
    instance = Instance(number, model, [r.vnum for r in rooms.values()], origin.vnum, rooms[start].vnum, rooms[end].vnum)
    st.instances[number] = instance
    _populate(srv, instance, zone, rng)
    return instance


def _populate(srv: Any, instance: Instance, zone: Any, rng: Random) -> None:
    """Mob e oggetti del modello, in celle a caso (mai l'ingresso)."""
    cells = [v for v in instance.vnums if v != instance.entry]
    for place in instance.model.mobs:
        for _ in range(place.count):
            if (mob := srv.mob_manager.get_new_instance(place.vnum)) is None:
                continue
            vnum = rng.choice(cells)
            zone.mobs[mob.instance_id] = mob
            mob.home_vnum = vnum
            mob.silent_move = True
            try:
                mob.move_to_room(vnum)
            finally:
                mob.silent_move = False
    for place in instance.model.objects:
        for _ in range(place.count):
            try:
                obj = srv.object_manager.get_new_instance(place.vnum)
            except ValueError:
                continue
            zone.objects[obj.instance_id] = obj
            srv.zone_manager.rooms[rng.choice(cells)].objects_present.append(obj)


def enter(who: Any, instance: Instance) -> None:
    """Porta `who` all'ingresso del labirinto, in silenzio: smette di combattere e vede la stanza."""
    from pachimud.fight.combat import stop_all_fighting_with  # in funzione: rompe un ciclo di import

    stop_all_fighting_with(who)
    who.fighting = None
    who.silent_move = True
    try:
        who.move_to_room(instance.entry)
    finally:
        who.silent_move = False


def occupied(manager: Any, instance: Instance) -> bool:
    """C'e' almeno un giocatore dentro."""
    return any(not c.is_mob for v in instance.vnums if (r := dict.get(manager.rooms, v)) is not None for c in r.characters_present)


def destroy(srv: Any, instance: Instance) -> None:
    """Toglie l'istanza: i giocatori tornano alla stanza di partenza (con il messaggio `maze.collapse`), i mob spariscono, le stanze con gli oggetti vanno via."""
    from pachimud.api import vanish  # in funzione: rompe un ciclo di import

    manager = srv.zone_manager
    st = state(manager)
    st.instances.pop(instance.number, None)
    for vnum in instance.vnums:
        if (room := dict.get(manager.rooms, vnum)) is None:
            continue
        for critter in list(room.characters_present):
            if critter.is_mob:
                vanish(critter)
                continue
            critter.tell(critter.t("maze.collapse"))
            critter.silent_move = True
            try:
                critter.move_to_room(instance.back)
            finally:
                critter.silent_move = False
    for vnum in instance.vnums:
        manager.rooms.pop(vnum, None)


def instance_at(manager: Any, vnum: int) -> Instance | None:
    """L'istanza che contiene la stanza `vnum` (`None` se non e' una stanza generata)."""
    return next((i for i in state(manager).instances.values() if i.number == (vnum - BASE) // SPAN), None) if vnum >= BASE else None


def clean(srv: Any, only_empty: bool = True) -> int:
    """Distrugge le istanze senza giocatori (o tutte, con `only_empty=False`); ritorna quante."""
    done = 0
    for instance in list(state(srv.zone_manager).instances.values()):
        if not only_empty or not occupied(srv.zone_manager, instance):
            destroy(srv, instance)
            done += 1
    return done


def update(srv: Any) -> None:
    """Ogni secondo: ogni minuto distrugge le istanze vuote da piu' di `empty_minutes`; una con dentro un giocatore riparte da zero."""
    st = state(srv.zone_manager)
    now = monotonic()
    if now - st.checked < CHECK_EVERY:
        return
    st.checked = now
    for instance in list(st.instances.values()):
        if occupied(srv.zone_manager, instance):
            instance.empty_since = None
        elif instance.empty_since is None:
            instance.empty_since = now
        elif now - instance.empty_since >= instance.model.empty_minutes * 60:
            destroy(srv, instance)
