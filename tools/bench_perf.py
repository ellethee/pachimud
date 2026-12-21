"""Benchmark delle prestazioni del giro del server (F11.3): reset delle zone, `mobile_activity`, salvataggio periodico e GMCP.

Crea in una cartella temporanea un mondo sintetico (`--zones` zone da `--rooms` stanze, `--mobs` reset di mob e `--objs` di
oggetti per zona) e un database SQLite vuoto, mai quello vero. Uso:

    uv run python tools/bench_perf.py [--zones 60] [--rooms 100] [--mobs 100] [--objs 100] [--players 300]
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import statistics as st
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent


def build_world(base: Path, zones: int, rooms: int, mobs: int, objs: int, stable: bool = False) -> None:
    """Scrive `zones` zone sintetiche in `base/zones`: stanze in fila, 8 prototipi di mob e di oggetti, `mobs`/`objs` reset.
    Di serie ogni reset aggiunge fino a 5 copie per stanza (il mondo cresce); con `stable` (`tools/load_test.py`) una per stanza e
    un tetto nel mondo per vnum, quindi i reset rimettono solo cio' che manca."""
    limit = 1 if stable else 5
    mob_cap = -(-mobs // 8) if stable else 100000
    obj_cap = -(-(mobs + objs) // 8) if stable else 100000  # stessi vnum per l'inventario dei mob e per gli oggetti a terra
    for z in range(zones):
        low = 10_000_000 + z * 1000
        d = base / "zones" / f"bench{z}"
        d.mkdir(parents=True)
        zone = {"zone_id": f"bench{z}", "builder": "bench", "vnum": 5000 + z, "name": f"bench{z}", "bottom_vnum": low, "top_vnum": low + 999,
                "lifespan_minutes": 5, "reset_mode": "ALWAYS"}
        (d / "zone.yaml").write_text(yaml.safe_dump(zone))
        rl = []
        for r in range(rooms):
            exits = {}
            if r + 1 < rooms:
                exits["east"] = {"target_vnum": low + r + 1}
            if r:
                exits["west"] = {"target_vnum": low + r - 1}
            rl.append({"vnum": low + r, "name": f"Stanza {z}-{r}", "description": "Una stanza di prova.\n", "sector_type": "FIELD",
                       "exits": exits})
        (d / "rooms.yaml").write_text(yaml.safe_dump({"rooms": rl}))
        mp = [{"vnum": low + 500 + k, "keywords": f"mob{k}", "short_description": f"un mob {k}", "long_description": "Un mob.",
               "detailed_description": "Un mob.", "level": 5, "thac0": 18, "armor_class": 5, "hp_dice": "3d8+10",
               "damage_dice": "1d6+2", "gold": 5, "experience": 20, "sex": "MALE", "alignment": 0,
               "flags": ["SCAVENGER"] if k % 3 == 0 else (["SENTINEL"] if k % 3 == 1 else [])} for k in range(8)]
        (d / "mobs.yaml").write_text(yaml.safe_dump({"mobs": mp}))
        op = [{"vnum": low + 500 + k, "keywords": f"obj{k}", "short_description": f"un oggetto {k}", "long_description": "Un oggetto.",
               "object_type": "TRASH", "weight": 1, "cost": 1, "wear_flags": ["TAKE"]} for k in range(8)]
        (d / "objects.yaml").write_text(yaml.safe_dump({"objects": op}))
        resets = {"resets": {
            "mobs": [{"mob_vnum": low + 500 + i % 8, "max_existing": mob_cap, "room_vnum": low + i % rooms, "room_limit": limit,
                      "inventory": [{"obj_vnum": low + 500 + i % 8, "max_existing": obj_cap}]} for i in range(mobs)],
            "objects": [{"obj_vnum": low + 500 + i % 8, "max_existing": obj_cap, "room_vnum": low + (i * 7) % rooms, "room_limit": limit}
                        for i in range(objs)]}}
        (d / "resets.yaml").write_text(yaml.safe_dump(resets))


def stat(xs: list[float]) -> str:
    """Media e massimo in millisecondi."""
    return f"media {st.mean(xs):8.1f} ms  max {max(xs):8.1f} ms"


def bench_crowd(srv: Any, players: int) -> None:
    """F12.12C: costo di un messaggio alla stanza (`Room.echo` con `actor`, `fight.messages.send`) con `players` giocatori finti
    (due lingue, uno su dieci cieco) nella stessa stanza e un mob in ascolto."""
    from pachimud.character.character import Character
    from pachimud.character.enums import Sex
    from pachimud.fight import messages
    from pachimud.server.player import Player

    class FakePlayer:
        """Il minimo di `Player` che serve a `Creature.message`/`t`."""

        t = Player.t

        def __init__(self, language: str) -> None:
            self.server, self.language = srv, language

        def send_message(self, text: str) -> None:
            """Butta il testo: si misura la composizione, non la rete."""

    room = srv.room(10_000_000)
    chars = []
    for i in range(players):
        c = Character(srv=srv, name=f"Pg{i}", sex=Sex.FEMALE if i % 2 else Sex.MALE)
        c.player = FakePlayer("it" if i % 3 else "en")  # type: ignore[assignment]
        if i % 10 == 9:
            c.affects["BLIND"] = 5
        c.room = room
        chars.append(c)
    actor, victim = chars[0], chars[1]
    for name, fn in (("Room.echo con actor", lambda: room.echo("commands.movement.move.room.left", exclude=(actor,), actor=actor, player=actor.name, direction="north")),
                     ("messages.send", lambda: messages.send(actor, victim, 7, "slash"))):
        for _ in range(20):
            fn()
        xs = []
        for _ in range(300):
            a = time.perf_counter()
            fn()
            xs.append((time.perf_counter() - a) * 1e6)
        print(f"{name} ({players} giocatori): mediana {st.median(xs):8.0f} us  min {min(xs):8.0f} us  ({st.median(xs) / players:.1f} us a destinatario)")
    for c in chars:
        c.room = None


def bench_gc(srv: Any, zm: Any, bench: list[Any]) -> None:
    """F12.12C: pause del GC nei giri veri (reset di zona, `mobile_activity`) e `gc.collect()` per generazione, con la config del
    server (`performance.gc_*`, se c'e'): stampa quante raccolte e la pausa massima per generazione."""
    import gc

    from pachimud.fight.combat import mobile_activity

    pauses: dict[int, list[float]] = {0: [], 1: [], 2: []}
    start = [0.0]

    def callback(phase: str, info: dict[str, int]) -> None:
        if phase == "start":
            start[0] = time.perf_counter()
        else:
            pauses[info["generation"]].append((time.perf_counter() - start[0]) * 1000)

    print(f"gc: soglie {gc.get_threshold()}, oggetti tracciati {len(gc.get_objects())}, congelati {gc.get_freeze_count()}")
    gc.callbacks.append(callback)
    try:
        for _ in range(10):
            for z in bench[:20]:
                zm.reset_zone(z)
            mobile_activity(srv)
    finally:
        gc.callbacks.remove(callback)
    for gen, xs in pauses.items():
        print(f"gc generazione {gen}: {len(xs):5d} raccolte, pausa media {st.mean(xs) if xs else 0:7.2f} ms, max {max(xs, default=0):7.2f} ms, "
              f"oltre 10 ms: {sum(x > 10 for x in xs)}, oltre 50 ms: {sum(x > 50 for x in xs)}")
    for gen in (0, 1, 2):
        a = time.perf_counter()
        gc.collect(gen)
        print(f"gc.collect({gen}) a freddo: {(time.perf_counter() - a) * 1000:.1f} ms")


async def main() -> None:
    """Costruisce il mondo, poi misura i quattro scenari e stampa i tempi."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--zones", type=int, default=60)
    ap.add_argument("--rooms", type=int, default=100)
    ap.add_argument("--mobs", type=int, default=100)
    ap.add_argument("--objs", type=int, default=100)
    ap.add_argument("--players", type=int, default=300)
    ap.add_argument("--minutes", type=int, default=12)
    ap.add_argument("--sleep-empty-zones", action="store_true", help="mobs.sleep_empty_zones: true")
    ap.add_argument("--profile", action="store_true", help="stampa il profilo cProfile di mobile_activity")
    ap.add_argument("--crowd", type=int, default=0, metavar="N", help="misura anche i messaggi di stanza con N giocatori nella stessa stanza")
    ap.add_argument("--stable", action="store_true", help="mondo stabile (una copia per stanza, tetto per vnum): i reset non aggiungono nulla, si misura la scansione")
    ap.add_argument("--gc-freeze", action="store_true", help="con --gc: `gc.collect()` e `gc.freeze()` dopo il caricamento del mondo")
    ap.add_argument("--gc-threshold", type=int, nargs=3, metavar=("G0", "G1", "G2"), help="con --gc: `gc.set_threshold`")
    ap.add_argument("--gc", action="store_true", help="misura anche le pause del garbage collector (callback di `gc`) e `gc.collect()`")
    args = ap.parse_args()
    logging.disable(logging.CRITICAL)
    sys.path.insert(0, str(ROOT / "src"))
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        build_world(tmp_path / "extra", args.zones, args.rooms, args.mobs, args.objs, stable=args.stable)
        cfg_file = tmp_path / "pachimud.yaml"
        cfg_file.write_text(yaml.safe_dump({
            "definition_path": str(ROOT / "definitions"), "default_language": "it", "start_room": 10_000_000,
            "database_url": f"sqlite+aiosqlite:///{tmp_path}/b.db", "port": 6998, "extra_definition_paths": [str(tmp_path / "extra")],
            "mobs": {"sleep_empty_zones": args.sleep_empty_zones}}))
        subprocess.run(["uv", "run", "pachimud", "db", "init", "--cfg-path", str(cfg_file)], check=True, capture_output=True, cwd=ROOT)
        from pachimud.fight.combat import mobile_activity
        from pachimud.server.instance import get_server

        srv = get_server(str(cfg_file))
        await srv.room_store.load()
        zm = srv.zone_manager
        zm.load_zones()
        bench = [z for z in zm.zones.values() if z.name.startswith("bench")]
        t0 = time.perf_counter()
        for z in bench:
            zm.load_zone(z)
        print(f"mondo: {len(bench)} zone, {len(zm.rooms)} stanze, {len(srv.mobs)} mob, {len(srv.objects)} oggetti; "
              f"caricamento + primo reset {time.perf_counter() - t0:.1f} s")

        if args.gc:
            import gc

            if args.gc_freeze:
                gc.collect()
                gc.freeze()
            if args.gc_threshold:
                gc.set_threshold(*args.gc_threshold)
            bench_gc(srv, zm, bench)
        if args.crowd:
            bench_crowd(srv, args.crowd)

        # 2. mobile_activity
        mobile_activity(srv)
        xs = []
        for _ in range(5):
            a = time.perf_counter()
            mobile_activity(srv)
            xs.append((time.perf_counter() - a) * 1000)
        n = len(srv.mobs)
        if args.profile:
            import cProfile
            import io
            import pstats

            pr = cProfile.Profile()
            pr.enable()
            mobile_activity(srv)
            pr.disable()
            out = io.StringIO()
            pstats.Stats(pr, stream=out).sort_stats("tottime").print_stats(14); pstats.Stats(pr, stream=out).print_callers("creature.py:497")
            print(out.getvalue()[:9000])
        print(f"mobile_activity ({n} mob):  {stat(xs)}  ({st.mean(xs) * 1000 / max(n, 1):.1f} us/mob)")

        # 1. reset delle zone
        xs = []
        for z in bench[:10] * (3 if args.stable else 1):  # mondo stabile: ogni zona 3 volte, i reset successivi non creano nulla
            a = time.perf_counter()
            if args.profile and z is bench[0]:
                import cProfile
                import io
                import pstats

                pr = cProfile.Profile()
                pr.enable()
                zm.reset_zone(z)
                pr.disable()
                out = io.StringIO()
                pstats.Stats(pr, stream=out).sort_stats("cumulative").print_stats(14)
                print(out.getvalue()[:5000])
            zm.reset_zone(z)
            xs.append((time.perf_counter() - a) * 1000)
        print(f"reset_zone (una zona, {len(srv.mobs)} mob nel mondo):  {stat(xs)}")
        per_minute, resets = [], []
        for _ in range(args.minutes):
            before = dict(zm.ages)
            a = time.perf_counter()
            zm.update_zones()
            per_minute.append((time.perf_counter() - a) * 1000)
            resets.append(sum(1 for k, v in zm.ages.items() if v < before.get(k, 0)))
        print(f"update_zones, {args.minutes} minuti (reset per minuto {resets}):  {stat(per_minute)}")

        # 3. salvataggio periodico con giocatori finti (ogni salvataggio simula 3 ms di I/O)
        from pachimud.server.tick import Ticker

        class FakeChar:
            async def save_if_dirty(self) -> bool:
                await asyncio.sleep(0.003)
                return True

        srv.pcs = {i: SimpleNamespace(character=FakeChar()) for i in range(args.players)}
        srv.linkdead = {}
        tk = Ticker(srv)
        a = time.perf_counter()
        await tk.save_characters()
        first = (time.perf_counter() - a) * 1000
        task = getattr(tk, "_save_task", None)  # dopo F11.3 il salvataggio gira in un task a parte
        if task is not None:
            await task
        print(f"save_characters ({args.players} giocatori, 3 ms di I/O ciascuno): il Ticker resta bloccato {first:.0f} ms; "
              f"salvataggio completo dopo {(time.perf_counter() - a) * 1000:.0f} ms")

        # 4. GMCP: quanti giocatori sincronizza ogni pulse (sync finto)
        from pachimud.server.gmcp import sync as gmcp_sync

        seen: list[int] = []
        cnt = 0

        def fake_sync(_p) -> None:  # noqa: ANN001
            nonlocal cnt
            cnt += 1

        gmcp_sync.sync = fake_sync  # type: ignore[assignment]
        for p in srv.pcs.values():
            p.gmcp_supports = {"char"}
        for pulse in range(1, 9):  # un giro del loop ogni 250 ms, come il Ticker
            cnt = 0
            tk.pulse = pulse
            if pulse % getattr(tk, "gmcp_every", 4) == 0:
                await tk.gmcp()
            seen.append(cnt)
        print(f"gmcp: giocatori sincronizzati in ognuno degli 8 pulse da 250 ms: {seen}")


if __name__ == "__main__":
    asyncio.run(main())
