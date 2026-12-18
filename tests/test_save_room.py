"""`SAVE_ROOM`: gli oggetti a terra restano dopo il riavvio, senza duplicare quelli dei reset."""

import asyncio
from contextlib import asynccontextmanager
from fakes import NS
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import pachimud.zone.room.models  # noqa: F401
from pachimud.config.balance import balance
from pachimud.database.base import Base
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import GenericProto
from pachimud.zone.room.saved import RoomObjectStore

PROTO = GenericProto(vnum=7, object_type="OTHER", keywords="sasso", short_description="un sasso", long_description="l")


def make_srv() -> Any:
    """Un server finto con DB SQLite di prova in memoria e un solo prototipo."""
    engine = create_async_engine("sqlite+aiosqlite://")

    async def create() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(create())
    factory = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def get_session():
        async with factory() as session:
            yield session

    counter = iter(range(1, 10_000))
    manager = NS(objects_protos={7: PROTO}, get_next_instance_id=lambda: next(counter))
    rooms = {1: NS(vnum=1, flags=["SAVE_ROOM"], objects_present=[Object(PROTO), Object(PROTO)]),
             2: NS(vnum=2, flags=[], objects_present=[Object(PROTO)])}
    return NS(get_session=get_session, object_manager=manager, zone_manager=NS(rooms=rooms))


def test_save_room_objects_survive_a_restart_and_only_in_flagged_rooms() -> None:
    srv = make_srv()
    store = RoomObjectStore(srv)
    assert asyncio.run(store.save()) == 1 and asyncio.run(store.save()) == 0  # niente di cambiato: niente scritture
    srv.zone_manager.rooms[1].objects_present.pop()
    assert asyncio.run(store.save()) == 1

    reborn = RoomObjectStore(srv)  # riavvio: cache vuota, DB uguale
    asyncio.run(reborn.load())
    assert set(reborn.cache) == {1} and len(reborn.cache[1]) == 1
    fresh = NS(vnum=1, flags=["save-room"], objects_present=[Object(PROTO)])  # il reset ne ha gia' messo uno: non si duplica
    other = NS(vnum=2, flags=[], objects_present=[Object(PROTO)])
    reborn.restore([fresh, other])
    assert len(fresh.objects_present) == 1 and len(other.objects_present) == 1


def test_save_room_keeps_at_most_fifty_objects() -> None:
    srv = make_srv()
    srv.zone_manager.rooms[1].objects_present = [Object(PROTO) for _ in range(60)]
    store = RoomObjectStore(srv)
    asyncio.run(store.save())
    assert len(store.cache[1]) == balance.objects.max_saved_per_room


def test_a_cancelled_save_leaves_the_rooms_to_save() -> None:
    """Il Ticker annullato all'arresto mentre scrive: le stanze restano da salvare e il salvataggio dell'arresto le scrive."""
    srv = make_srv()
    store = RoomObjectStore(srv)
    real = srv.get_session

    @asynccontextmanager
    async def stuck():
        await asyncio.sleep(10)  # il database non risponde
        yield None

    async def scenario() -> int:
        srv.get_session = stuck
        task = asyncio.create_task(store.save())
        await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        srv.get_session = real
        return await store.save()

    assert asyncio.run(scenario()) == 1
