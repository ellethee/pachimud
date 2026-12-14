"""`spawn`: i task lanciati e dimenticati restano referenziati e le loro eccezioni finiscono nel log."""

import asyncio
import gc
import logging

from pachimud.common.helpers import tasks


def test_spawn_tiene_il_riferimento_e_logga_le_eccezioni(caplog) -> None:
    async def boom() -> None:
        await asyncio.sleep(0)
        raise RuntimeError("task rotto")

    async def ok(done: list[int]) -> None:
        await asyncio.sleep(0)
        done.append(1)

    async def main() -> list[int]:
        done: list[int] = []
        first = tasks.spawn(ok(done))
        assert first in tasks._tasks  # il riferimento forte c'e' mentre gira
        gc.collect()
        tasks.spawn(boom())
        await asyncio.sleep(0.05)
        return done

    with caplog.at_level(logging.ERROR, logger=tasks.log.name):
        done = asyncio.run(main())
    assert done == [1] and not tasks._tasks and "task rotto" in caplog.text
