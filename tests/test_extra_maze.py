"""Estensione `pachimud.extras.maze`: griglia perfetta, istanze (creazione, tetto, distruzione, pulizia) e azioni dei trigger."""

from random import Random
from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud.extras.maze import actions, build, service
from pachimud.extras.maze.schema import LoaderMaze, LoaderMazeFile, MazePlace
from pachimud.zone.lazy_rooms import LazyRooms
from pachimud.zone.room.enums import Direction
from pachimud.zone.room.room import Room


class Critter:
    """Un personaggio finto che sa muoversi fra stanze vere."""

    srv: Any = None

    def __init__(self, room: Room, mob: bool = False, name: str = "Eroe") -> None:
        self.is_mob, self.name, self.keywords, self.fighting, self.silent_move = mob, name, name.lower(), None, False
        self.said: list[str] = []
        self.room = room
        room.characters_present.append(self)  # type: ignore[arg-type]

    def move_to_room(self, vnum: int) -> None:
        self.room.characters_present.remove(self)  # type: ignore[arg-type]
        self.room = self.srv.zone_manager.rooms[vnum]
        self.room.characters_present.append(self)  # type: ignore[arg-type]

    def tell(self, *lines: str) -> None:
        self.said.extend(lines)

    def t(self, key: str, **kw: Any) -> str:
        return key


def model(**kw: Any) -> LoaderMaze:
    return LoaderMaze(id=kw.pop("id", "prova"), name="Cunicolo", width=kw.pop("width", 5), height=kw.pop("height", 4), **kw)


@pytest.fixture
def world(monkeypatch: Any) -> Any:
    """Un `ZoneManager` finto con una stanza d'ingresso (1), un modello e i giocatori che si muovono."""
    manager = NS(rooms=LazyRooms())
    zone = NS(vnum=1, mobs={}, objects={})
    origin = Room(vnum=1, zone=zone, manager=manager)  # type: ignore[arg-type]
    manager.rooms[1] = origin
    srv = NS(zone_manager=manager, mob_manager=NS(get_new_instance=lambda v: None), object_manager=NS(get_new_instance=lambda v: None))
    Critter.srv = srv
    service.state(manager).models["prova"] = (model(), zone)
    monkeypatch.setattr("pachimud.fight.combat.stop_all_fighting_with", lambda c: None)
    return NS(srv=srv, manager=manager, origin=origin, zone=zone)


def test_la_griglia_e_perfetta() -> None:
    passages = build.carve(6, 5, Random(1))
    assert len(passages) == 30
    assert sum(len(d) for d in passages.values()) == 2 * 29  # un solo percorso fra due celle: celle - 1 passaggi, ciascuno visto da due lati
    assert all(direction.opposite in passages[(x + build.STEPS[direction][0], y + build.STEPS[direction][1])]
               for (x, y), ds in passages.items() for direction in ds)
    far = build.farthest(passages, (0, 4))
    assert far != (0, 4)


def test_lo_schema_rifiuta_dimensioni_e_settore_sbagliati() -> None:
    LoaderMazeFile.model_validate({"mazes": [{"id": "a", "name": "x", "width": 3, "height": 3}]})
    for bad in ({"width": 1}, {"width": 51}, {"sector_type": "NIENTE"}, {"id": "con spazio"}, {"mobs": [{"vnum": 1, "count": 0}]}):
        with pytest.raises(ValueError):
            LoaderMazeFile.model_validate({"mazes": [{"id": "a", "name": "x", "width": 3, "height": 3, **bad}]})


def test_si_genera_con_ingresso_e_uscita(world: Any) -> None:
    inst = service.generate(world.srv, "prova", world.origin, Random(2))
    assert inst is not None and len(inst.vnums) == 20
    entry, finish = world.manager.rooms[inst.entry], world.manager.rooms[inst.finish]
    assert entry.exits[Direction.SOUTH].target_vnum == 1  # si torna alla stanza di partenza
    assert any(e.target_vnum == 1 for e in finish.exits.values()) and inst.finish != inst.entry
    assert service.instance_at(world.manager, inst.entry) is inst and service.instance_at(world.manager, 1) is None


def test_l_uscita_porta_alla_stanza_del_modello(world: Any) -> None:
    world.manager.rooms[7] = Room(vnum=7, manager=world.manager)
    service.state(world.manager).models["tesoro"] = (model(id="tesoro", exit_vnum=7), world.zone)
    inst = service.generate(world.srv, "tesoro", world.origin, Random(3))
    assert inst is not None and any(e.target_vnum == 7 for e in world.manager.rooms[inst.finish].exits.values())


def test_il_tetto_e_il_modello_sconosciuto(world: Any) -> None:
    service.state(world.manager).models["prova"] = (model(max_instances=2), world.zone)
    assert service.generate(world.srv, "prova", world.origin) and service.generate(world.srv, "prova", world.origin)
    assert service.generate(world.srv, "prova", world.origin) is None
    assert service.generate(world.srv, "non_c_e", world.origin) is None


def test_mob_e_oggetti_nelle_celle(world: Any) -> None:
    mobs = []

    def new_mob(vnum: int) -> Any:
        mob = Critter(world.origin, mob=True, name="Topo")
        mob.instance_id = len(mobs) + 100  # type: ignore[attr-defined]
        mobs.append(mob)
        return mob

    objs = []

    def new_obj(vnum: int) -> Any:
        obj = NS(instance_id=len(objs) + 500)
        objs.append(obj)
        return obj

    world.srv.mob_manager.get_new_instance, world.srv.object_manager.get_new_instance = new_mob, new_obj
    service.state(world.manager).models["prova"] = (model(mobs=[MazePlace(vnum=1, count=3)], objects=[MazePlace(vnum=2, count=2)]), world.zone)
    inst = service.generate(world.srv, "prova", world.origin, Random(4))
    assert inst is not None and len(mobs) == 3 and len(objs) == 2
    assert all(m.room.vnum in inst.vnums and m.room.vnum != inst.entry for m in mobs)
    assert sum(len(world.manager.rooms[v].objects_present) for v in inst.vnums) == 2


def test_distrugge_riporta_fuori_i_giocatori(world: Any) -> None:
    inst = service.generate(world.srv, "prova", world.origin, Random(5))
    assert inst is not None
    hero = Critter(world.manager.rooms[inst.entry])
    service.destroy(world.srv, inst)
    assert hero.room is world.origin and hero.said == ["maze.collapse"]
    assert inst.entry not in world.manager.rooms and not service.state(world.manager).instances


def test_la_pulizia_lascia_chi_e_occupato(world: Any) -> None:
    busy = service.generate(world.srv, "prova", world.origin, Random(6))
    empty = service.generate(world.srv, "prova", world.origin, Random(7))
    assert busy and empty
    Critter(world.manager.rooms[busy.entry])
    assert service.clean(world.srv) == 1
    assert list(service.state(world.manager).instances) == [busy.number]
    assert service.clean(world.srv, only_empty=False) == 1


def test_un_labirinto_vuoto_crolla_dopo_i_minuti(world: Any, monkeypatch: Any) -> None:
    inst = service.generate(world.srv, "prova", world.origin, Random(8))
    assert inst is not None
    clock = [1000.0]
    monkeypatch.setattr(service, "monotonic", lambda: clock[0])
    service.update(world.srv)  # il primo giro segna l'inizio del vuoto
    assert inst.empty_since == 1000.0
    clock[0] += 599
    service.update(world.srv)
    assert service.state(world.manager).instances
    clock[0] += 61
    service.update(world.srv)
    assert not service.state(world.manager).instances


def ctx(world: Any, actor: Any = None, owner: Any = None) -> Any:
    """Un `Ctx` finto (stanza, mob o oggetto che ha il trigger)."""
    return NS(srv=world.srv, owner=owner or world.origin, actor=actor, room=world.origin, text="", item=None)


def test_mpgenerate_porta_il_gruppo_e_mpdestroy_lo_riporta(world: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(actions, "group_members", lambda leader: [leader])
    hero = Critter(world.origin)
    actions.mpgenerate(["prova", "Eroe"], ctx(world, hero))
    (inst,) = service.state(world.manager).instances.values()
    assert hero.room.vnum == inst.entry
    inside = NS(srv=world.srv, owner=world.manager.rooms[inst.entry], actor=hero, room=world.manager.rooms[inst.entry], text="", item=None)
    actions.mpdestroy([], inside)  # type: ignore[arg-type]
    assert hero.room is world.origin and not service.state(world.manager).instances


def test_mpgenerate_senza_nessuno_non_crea(world: Any) -> None:
    actions.mpgenerate(["prova"], ctx(world))
    assert not service.state(world.manager).instances
    actions.mpgenerate([], ctx(world))


def test_mpdestroy_per_modello_e_mpclean(world: Any) -> None:
    a, b = (service.generate(world.srv, "prova", world.origin, Random(n)) for n in (9, 10))
    assert a and b
    actions.mpdestroy(["prova"], ctx(world))
    assert not service.state(world.manager).instances
    service.generate(world.srv, "prova", world.origin)
    actions.mpclean([], ctx(world))
    assert not service.state(world.manager).instances


def test_validate_segnala_riferimenti_e_doppioni(tmp_path: Any) -> None:
    from pachimud.extras.maze.check import check_maze

    found: list[str] = []
    report: Any = NS(add=lambda level, code, *a: found.append(code))
    bad = {"id": "a", "name": "x", "width": 3, "height": 3, "flags": ["NON_C_E"], "mobs": [{"vnum": 9}], "objects": [{"vnum": 8}], "exit_vnum": 7}
    data = LoaderMazeFile.model_validate({"mazes": [bad, {**bad, "width": 40, "height": 40}]})
    f = tmp_path / "mazes.yaml"
    f.write_text("mazes: []\n")
    check_maze(report, [(data, f, None)], {}, {}, {})
    assert {"maze-duplicate", "maze-flag-unknown", "maze-mob-missing", "maze-object-missing", "maze-exit-missing", "maze-big"} <= set(found)
