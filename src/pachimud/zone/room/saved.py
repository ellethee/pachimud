"""`SAVE_ROOM`: gli oggetti a terra restano dopo il riavvio."""

from __future__ import annotations

from collections.abc import Iterable
from logging import getLogger
from typing import Any

from sqlalchemy import select

from pachimud.object.object import Object
from pachimud.zone.room.flag_helpers import room_has_flag
from pachimud.zone.room.models import RoomObjects

log = getLogger(__name__)

MAX_SAVED_OBJECTS = 50
"""Al massimo cosi' tanti oggetti per stanza ."""


class RoomObjectStore:
    """Copia in memoria di `room_objects`: `cache[vnum]` e' l'ultimo elenco salvato di ogni stanza."""

    def __init__(self, srv: Any) -> None:
        self.srv = srv
        self.cache: dict[int, list[dict]] = {}
        self.failed: list[int] = []
        """Le stanze che l'ultimo `save` non ha scritto (vuoto se e' andato bene)."""

    async def load(self) -> None:
        """Legge la tabella; un errore del DB e' loggato e il gioco parte senza oggetti salvati."""
        try:
            async with self.srv.get_session() as session:
                rows = (await session.execute(select(RoomObjects))).scalars().all()
        except Exception:
            log.exception("SAVE_ROOM: impossibile leggere gli oggetti delle stanze")
            return
        self.cache = {row.room_vnum: list(row.objects) for row in rows}

    def snapshot(self, rooms: Iterable[Any]) -> list[int]:
        """Aggiorna la copia con gli oggetti attuali delle stanze `SAVE_ROOM` di `rooms`; ritorna i vnum cambiati."""
        changed = []
        for room in rooms:
            if not room_has_flag(room, "SAVE_ROOM"):
                continue
            data = [o.to_json() for o in room.objects_present[:MAX_SAVED_OBJECTS]]
            if self.cache.get(room.vnum) != data:
                self.cache[room.vnum] = data
                changed.append(room.vnum)
        return changed

    def restore(self, rooms: Iterable[Any]) -> None:
        """Sostituisce gli oggetti delle stanze `SAVE_ROOM` con quelli salvati (prima del reset: lui aggiunge solo cio' che manca)."""
        manager = self.srv.object_manager

        def new_instance(vnum: int) -> Object:
            """Istanza dal prototipo, fuori dal registro dei reset (come `load_inventory`)."""
            if (proto := manager.objects_protos.get(vnum)) is None:
                raise ValueError(f"vnum {vnum} sconosciuto")
            obj = Object.from_proto(proto)
            obj.instance_id = manager.get_next_instance_id()
            return obj

        for room in rooms:
            if not room_has_flag(room, "SAVE_ROOM") or room.vnum not in self.cache:
                continue
            objects = []
            for entry in self.cache[room.vnum]:
                try:
                    objects.append(Object.from_json(entry, new_instance))
                except (ValueError, KeyError):
                    log.warning("SAVE_ROOM: oggetto %s della stanza %s non piu' valido: saltato.", entry.get("vnum"), room.vnum)
            room.objects_present[:] = objects

    async def save(self) -> int:
        """Scrive su DB le stanze `SAVE_ROOM` cambiate dall'ultimo salvataggio; ritorna quante. Un errore e' loggato e
        la stanza si riprova al prossimo giro."""
        previous = dict(self.cache)
        changed = self.snapshot(self.srv.zone_manager.rooms.values())
        self.failed = []
        if not changed:
            return 0
        try:
            async with self.srv.get_session() as session:
                for vnum in changed:
                    await session.merge(RoomObjects(room_vnum=vnum, objects=self.cache[vnum]))
                await session.commit()
        except BaseException as exc:
            self.cache = previous  # le stanze risultano ancora da salvare (anche se annullato: l'arresto le riscrive)
            if not isinstance(exc, Exception):
                raise
            log.exception("SAVE_ROOM: salvataggio fallito")
            self.failed = changed
            return 0
        return len(changed)
