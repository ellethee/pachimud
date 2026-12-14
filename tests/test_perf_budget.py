"""Tetti di prestazione (F12.4): con un carico piccolo e deterministico i giri del server restano sotto soglie larghe.

Fuori dalla suite di serie (marker `perf`, escluso da `addopts`): dipendono dalla macchina. Si lanciano con `uv run pytest -q -m perf`
(`-s` stampa le misure).
Le soglie sono circa 5 volte le misure su un i7-1165G7 (docs/prestazioni.md, «Tetti dei test»): un test che fallisce indica un
peggioramento di diverse volte, non una macchina un po' piu' lenta.
"""

import asyncio
import importlib.util
import random
import time
from collections.abc import Callable, Coroutine, Iterator
from pathlib import Path
from typing import Any

import pytest

from pachimud.fight.combat import mobile_activity, perform_violence, perform_violence_async, set_fighting
from pachimud.server import instance
from pachimud.server.pachimud_server import PachimudServer
from pachimud.server.tick import BUDGET_MS, Ticker

from integration.harness import Client, init_db, start_game, write_zone

pytestmark = pytest.mark.perf

ROOT = Path(__file__).parent.parent
ZONES = 20
"""Zone sintetiche di `tools/bench_perf.py` (100 stanze, 100 mob e 100 oggetti ciascuna) oltre a Ravnfjord."""
RESET_ZONE_MS = 50
"""Tetto di un reset di zona con ~2000 mob e ~4000 oggetti nel mondo (misura: 4,5-9 ms)."""
RESET_ALL_MS = 500
"""Tetto del reset di tutte le 21 zone, una dopo l'altra (misura: 67-106 ms)."""
MOBILE_MS = 350
"""Tetto di un giro dei mob (`mobile_activity`) su ~2000 mob (misura: 56-67 ms)."""
VIOLENCE_MS = 20
"""Tetto di un round di combattimento con 50 mob che combattono, senza giocatori a guardare (misura: 2-4 ms)."""
SAVE_50_MS = 1000
"""Tetto del salvataggio periodico di 50 personaggi cambiati su SQLite (misura: 116-126 ms; margine piu' largo: dipende dal disco)."""
CROWD_VIOLENCE_MS = 2500
"""Tetto di un round con 50 giocatori nella stessa stanza, ognuno contro un mob (misura: 350-520 ms): ogni colpo si scrive a tutti i
presenti, il costo cresce col quadrato della folla (docs/prestazioni.md)."""
CROWD_BLOCK_MS = 150
"""Tetto del blocco piu' lungo del loop durante quel round fatto dal Ticker (`perform_violence_async`, cede ogni ~20 ms; misura: 49-65 ms con la macchina carica, contro 650-1300 ms del round fatto tutto di fila)."""


def _bench_world() -> Callable[..., None]:
    """`build_world` di `tools/bench_perf.py` (gli strumenti non sono un pacchetto)."""
    spec = importlib.util.spec_from_file_location("bench_perf", ROOT / "tools" / "bench_perf.py")
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod.build_world


@pytest.fixture
def world(tmp_path: Path, make_cfg: Callable[..., Path]) -> Iterator[PachimudServer]:
    """Un server senza rete con Ravnfjord e `ZONES` zone sintetiche stabili, tutte caricate (primo reset fatto); caso fisso."""
    _bench_world()(tmp_path / "extra", ZONES, 100, 100, 100, stable=True)
    srv = PachimudServer(make_cfg(extra_definition_paths=[str(tmp_path / "extra")]))
    random.seed(12)
    srv.zone_manager.load_zone_by_room(400000)
    for zone in list(srv.zone_manager.zones.values()):
        if zone.name.startswith("bench"):
            srv.zone_manager.load_zone(zone)
    yield srv


def _ms(fn: Callable[[], object]) -> float:
    """Millisecondi di una chiamata."""
    t0 = time.perf_counter()
    fn()
    return (time.perf_counter() - t0) * 1000


def test_reset_of_every_zone(world: PachimudServer) -> None:
    zones = [z for z in world.zone_manager.zones.values() if z.rooms]
    assert len(zones) == ZONES + 1 and len(world.mobs) >= ZONES * 100
    times = [_ms(lambda z=z: world.zone_manager.reset_zone(z)) for z in zones]
    print(f"reset: max {max(times):.1f} ms, tutte {sum(times):.0f} ms")
    assert max(times) < RESET_ZONE_MS, f"reset piu' lento: {max(times):.1f} ms"
    assert sum(times) < RESET_ALL_MS, f"reset di tutte le zone: {sum(times):.0f} ms"


def test_mobile_activity(world: PachimudServer) -> None:
    mobile_activity(world)  # il primo giro riempie le cache
    times = [_ms(lambda: mobile_activity(world)) for _ in range(5)]
    print(f"mobile_activity ({len(world.mobs)} mob): {[round(t, 1) for t in times]} ms")
    assert max(times) < MOBILE_MS, f"giro dei mob: {times}"


def test_violence_round_with_50_fighters(world: PachimudServer) -> None:
    rooms = [r for r in world.zone_manager.zones[400].rooms.values() if "PEACEFUL" not in str(r.flags).upper()]
    fighters = []
    for i in range(25):  # 25 coppie di mob che si picchiano senza morire, in stanze diverse di Ravnfjord
        pair = [mob for k in (1, 4) if (mob := world.mob_manager.get_new_instance(10_000_500 + k))]  # due SENTINEL delle zone sintetiche
        assert len(pair) == 2
        for mob in pair:
            mob.hit_points_max = mob.hit_points_current = 10**6
            mob.move_to_room(rooms[i % len(rooms)].vnum)
        set_fighting(pair[0], pair[1])
        set_fighting(pair[1], pair[0])
        fighters += pair
    perform_violence(world)
    times = [_ms(lambda: perform_violence(world)) for _ in range(20)]
    print(f"violence (50 mob): max {max(times):.1f} ms")
    assert all(m.fighting is not None for m in fighters)
    assert max(times) < VIOLENCE_MS, f"round di combattimento: media {sum(times) / len(times):.1f} ms, max {max(times):.1f} ms"


async def _longest_block(work: Coroutine[Any, Any, None]) -> float:
    """Esegue `work` e ritorna in ms il tempo piu' lungo in cui il loop non ha potuto servire altri (un battito che cede sempre)."""
    gaps: list[float] = []

    async def beat() -> None:
        last = time.perf_counter()
        while True:
            await asyncio.sleep(0)
            now = time.perf_counter()
            gaps.append((now - last) * 1000)
            last = now

    task = asyncio.create_task(beat())
    await asyncio.sleep(0)
    await work
    task.cancel()
    return max(gaps)


@pytest.fixture
def small_cfg(tmp_path: Path, make_cfg: Callable[..., Path]) -> Path:
    """La zona minima dei test d'integrazione su un SQLite nuovo (sempre SQLite: il tetto e' tarato li'), pulse veloci."""
    cfg = make_cfg(extra_definition_paths=[str(write_zone(tmp_path / "world"))], start_room=770000, pulse_ms=25, mobs={"alive": False},
                   logging={"level": "WARNING"}, protocols={"mccp": False, "mssp": {"enabled": False}})
    init_db(cfg)
    return cfg


async def test_periodic_save_and_pulses_with_50_players(small_cfg: Path) -> None:
    """50 giocatori veri (telnet) su SQLite: il salvataggio periodico di tutti (cambiati) e i pulse del Ticker col server acceso."""
    game = await start_game(small_cfg)
    clients: list[Client] = []
    try:
        gate = asyncio.Semaphore(10)

        async def join(i: int) -> None:
            async with gate:
                c = await Client.connect(game.port)
                await c.create_account_and_character(f"perf{i:02d}", "Perf" + chr(97 + i // 26) + chr(97 + i % 26))
                clients.append(c)

        await asyncio.gather(*(join(i) for i in range(50)))
        characters = [p.character for p in game.server.pcs.values()]
        assert len(characters) == 50
        ticker = game.server.ticker
        assert ticker is not None
        ticker.timings.clear()
        await asyncio.sleep(2)  # 80 pulse col server acceso e 50 giocatori fermi
        pulse, lag = ticker.timings["pulse"].summary(), ticker.timings["lag"].summary()
        for ch in characters:
            ch.dirty = True
        t0 = time.perf_counter()
        await Ticker(game.server)._save_all_characters()
        save_ms = (time.perf_counter() - t0) * 1000
        for ch in characters:  # tutti nella stanza iniziale, ognuno contro il suo topo; nessuno muore
            rat = game.server.mob_manager.get_new_instance(770000)
            assert rat is not None
            rat.move_to_room(ch.room.vnum)
            for fighter in (ch, rat):
                fighter.hit_points_max = fighter.hit_points_current = 10**6
            set_fighting(ch, rat)
            set_fighting(rat, ch)
        crowd = [_ms(lambda: perform_violence(game.server)) for _ in range(5)]
        assert all(ch.fighting is not None for ch in characters)
        block = await _longest_block(perform_violence_async(game.server))
    finally:
        for c in clients:
            c.close()
        await game.stop()
    assert pulse["count"] >= 40 and pulse["p95_ms"] < BUDGET_MS and lag["p95_ms"] < BUDGET_MS, (pulse, lag)
    print(f"pulse p95 {pulse['p95_ms']} ms, lag p95 {lag['p95_ms']} ms, salvataggio {save_ms:.0f} ms, round in folla {crowd}, "
          f"blocco piu' lungo del loop nel round del Ticker {block:.1f} ms")
    assert save_ms < SAVE_50_MS, f"salvataggio di 50 personaggi: {save_ms:.0f} ms"
    assert max(crowd) < CROWD_VIOLENCE_MS, f"round con 50 giocatori nella stessa stanza: {crowd}"
    assert block < CROWD_BLOCK_MS, f"il round in folla ha bloccato il loop per {block:.1f} ms"
    assert instance._instance is None
