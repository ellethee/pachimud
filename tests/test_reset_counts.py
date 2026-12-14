"""F12.12C, prestazioni: i conteggi del reset di zona (oggetti e mob per vnum, per stanza) si calcolano una volta per reset e solo
per cio' che i reset della zona guardano. Il mondo che ne esce non cambia: qui una fotografia di tre reset di fila (caso fisso) e
il confronto del conteggio degli oggetti con la scansione per generatori di prima."""

import hashlib
import importlib.util
import random
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from pachimud.object.object import Object
from pachimud.server.pachimud_server import PachimudServer

ROOT = Path(__file__).parent.parent
LOW = 10_000_000
"""Primo vnum della prima zona sintetica di `build_world` (prototipi 500-507)."""


def _build_world() -> Callable[..., None]:
    """`build_world` di `tools/bench_perf.py` (gli strumenti non sono un pacchetto)."""
    spec = importlib.util.spec_from_file_location("bench_perf", ROOT / "tools" / "bench_perf.py")
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod.build_world


def _world(tmp_path: Path, make_cfg: Callable[..., Path], zones: int, rooms: int, mobs: int, objs: int, stable: bool) -> PachimudServer:
    """Un server senza rete con `zones` zone sintetiche (ancora da caricare con `_load`)."""
    _build_world()(tmp_path / "extra", zones, rooms, mobs, objs, stable=stable)
    srv = PachimudServer(make_cfg(extra_definition_paths=[str(tmp_path / "extra")]))
    srv.zone_manager.load_zone_by_room(400000)
    return srv


def _digest(srv: PachimudServer) -> str:
    """Impronta del contenuto del mondo: ogni mob (stanza, casa, inventario, equipaggiamento) e ogni oggetto a terra, con i contenuti."""

    def obj(o: Object) -> str:
        return f"{o.vnum}[{','.join(sorted(obj(c) for c in o.contents))}]"

    rows = [f"mob {m.current_room_vnum} {m.vnum} home={m.home_vnum} inv={sorted(obj(o) for o in m.inventory)} "
            f"eq={sorted((str(k), obj(o)) for k, o in m.equipped.items())}" for m in srv.mob_manager.mobs.values()]
    rows += [f"obj {room.vnum} {obj(o)}" for room in srv.zone_manager.rooms.values() for o in room.objects_present]
    return hashlib.sha256("\n".join(sorted(rows)).encode()).hexdigest()[:16]


@pytest.mark.parametrize(("stable", "expected"), [(False, "b5984c197eb05913"), (True, "7a5b11cc82e62492")])
def test_tre_reset_di_fila_lasciano_lo_stesso_mondo(tmp_path: Path, make_cfg: Callable[..., Path], stable: bool, expected: str) -> None:
    """Caso fisso (seme del caso): 3 zone, tre reset ciascuna; con `stable` (un tetto per vnum) i reset dopo il primo non aggiungono."""
    random.seed(7)  # prima di caricare: anche il primo reset di Ravnfjord tira a caso
    srv = _world(tmp_path, make_cfg, 3, 20, 30, 30, stable)
    zones = [z for z in srv.zone_manager.zones.values() if z.name.startswith("bench")]
    assert len(zones) == 3
    for zone in zones:
        srv.zone_manager.load_zone(zone)
    after_first = len(srv.mob_manager.mobs)
    for _ in range(2):
        for zone in zones:
            srv.zone_manager.reset_zone(zone)
    if stable:
        assert len(srv.mob_manager.mobs) == after_first  # i tetti per vnum tengono fermo il mondo
    assert _digest(srv) == expected


def test_il_conteggio_degli_oggetti_e_quello_della_scansione_per_generatori(tmp_path: Path, make_cfg: Callable[..., Path]) -> None:
    """Oggetti a terra, in contenitori annidati, nell'inventario e addosso ai mob e ai giocatori: stessi conteggi per vnum."""
    srv = _world(tmp_path, make_cfg, 2, 10, 20, 20, False)
    zm = srv.zone_manager
    for zone in [z for z in zm.zones.values() if z.name.startswith("bench")]:
        zm.load_zone(zone)
    bag, coin, inner = (srv.object_manager.get_new_instance(LOW + 500 + k) for k in range(3))
    bag.contents.append(coin)
    coin.contents.append(inner)  # un contenitore dentro un contenitore
    next(r for r in zm.rooms.values() if r.vnum >= LOW).objects_present.append(bag)
    srv.pcs = {1: NS(character=NS(inventory=[srv.object_manager.get_new_instance(LOW + 503)], equipped={}))}  # type: ignore[assignment]
    expected: dict[int, int] = {}
    for o in zm._objects_in_world():
        expected[o.vnum] = expected.get(o.vnum, 0) + 1
    assert sum(expected.values()) > 40 and expected[LOW + 502] >= 1 and expected[LOW + 503] >= 1
    assert zm._count_objects() == expected
