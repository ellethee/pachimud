"""Trigger fase 3: `random` di stanze e oggetti, ricarica a caldo, comandi MP, nuove condizioni `if`."""

from types import SimpleNamespace as NS
from typing import Any

import pytest
from test_mob_alive import mob, player, world  # noqa: F401 - fixture: tre stanze in fila e un mondo senza server

from pachimud.config.schema.pachimud import TriggersConfig
from pachimud.mob.mob import Mob
from pachimud.trigger import Trigger, engine
from pachimud.trigger.schema import Condition


def trig(type_: str = "random", *actions: Any, **kw: Any) -> Trigger:
    kw.setdefault("actions", list(actions) or ["mpecho Boom"])
    return Trigger(type=type_, **kw)  # type: ignore[arg-type]


# --- random di stanze e oggetti ---


def _srv(rooms: dict[int, Any], protos: dict[int, Any], cfg: TriggersConfig | None = None, mobs: dict[int, Any] | None = None) -> Any:
    return NS(zone_manager=NS(rooms=rooms), object_manager=NS(objects_protos=protos), mob_manager=NS(mobs=mobs or {}), pcs={},
              cfg=NS(triggers=cfg or TriggersConfig()))


def _obj(vnum: int, *scripts: Trigger, contents: list[Any] | None = None) -> Any:
    return NS(vnum=vnum, short_description=f"cosa{vnum}", contents=contents or [], proto=NS(scripts=list(scripts)))


def test_world_random_fires_rooms_and_objects_everywhere() -> None:
    seen: list[str] = []
    ch = NS(message=seen.append)
    ground, inner, carried = _obj(1, trig(actions=["mpecho a terra"])), _obj(2, trig(actions=["mpecho dentro"])), _obj(3, trig(actions=["mpecho addosso"]))
    ground.contents = [inner]
    quiet = _obj(4)
    room = NS(vnum=1, is_void=False, characters_present=[ch], objects_present=[ground, quiet], triggers=[trig(actions=["mpecho stanza"])])
    holder = NS(room=room, inventory=[carried], equipped={})
    protos = {o.vnum: o.proto for o in (ground, inner, carried, quiet)}
    engine.new_pulse()
    engine.world_random(_srv({1: room}, protos, mobs={1: holder}))
    assert sorted(seen) == ["a terra", "addosso", "dentro", "stanza"]


def test_world_random_respects_chance_switch_and_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    room = NS(vnum=1, is_void=False, characters_present=[NS(message=seen.append)], objects_present=[], triggers=[trig(chance=10)])
    monkeypatch.setattr(engine, "randint", lambda a, b: 50)
    engine.new_pulse()
    engine.world_random(_srv({1: room}, {}))
    assert seen == []  # chance 10, tira 50
    room.triggers = [trig(chance=60)]
    engine.world_random(_srv({1: room}, {}, TriggersConfig(enabled=False)))
    assert seen == []  # interruttore spento
    engine.world_random(_srv({1: room}, {}, TriggersConfig(max_actions_per_pulse=1)))
    engine.world_random(_srv({1: room}, {}, TriggersConfig(max_actions_per_pulse=1)))
    assert seen == ["Boom"]  # il secondo giro dello stesso impulso supera il limite


def test_random_is_allowed_for_objects_and_rooms() -> None:
    from pachimud.trigger.schema import OWNER_TYPES

    assert "random" in OWNER_TYPES["object"] and "random" in OWNER_TYPES["room"]


def test_alive_tick_runs_world_random(world: Any) -> None:
    from pachimud.mob import behavior

    seen: list[str] = []
    room = world.rooms[1]
    room.triggers, room.manager = [trig()], None
    room.characters_present.append(NS(message=seen.append))
    world.srv.zone_manager, world.srv.object_manager = NS(rooms=world.rooms), NS(objects_protos={})
    world.srv.mob_manager = NS(mobs={})
    behavior.alive_tick(world.srv)
    assert seen == ["Boom"]


# --- ricarica a caldo ---


def test_refresh_triggers_updates_live_mobs_and_objects() -> None:
    from pachimud.zone.manager import ZoneManager

    new_t = [trig("greet", "say nuovo")]
    old_proto = NS(scripts=[])
    new_proto = NS(scripts=new_t)
    m = NS(vnum=5, triggers=[trig("greet", "say vecchio")])
    o = NS(vnum=7, proto=old_proto)
    other = NS(vnum=8, proto=old_proto)
    srv = NS(mob_manager=NS(mobs={1: m}, mobs_protos={5: NS(triggers=new_t)}), object_manager=NS(objects_protos={7: new_proto}))
    ZoneManager.refresh_triggers(NS(srv=srv, _objects_in_world=lambda: iter([o, other])))  # type: ignore[arg-type]
    assert m.triggers == new_t and engine.triggers_of(o) == new_t and other.proto is old_proto


# --- comandi MP ---


@pytest.fixture
def mp(world: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Un mondo con un mob in stanza 1, un giocatore e il server minimo per i comandi MP."""
    for r in world.rooms.values():
        r.zone = None
    srv = world.srv
    srv.cfg = NS(triggers=TriggersConfig(max_spawned=2))
    srv.mob_manager = NS(mobs=srv.mobs, get_new_instance=lambda v: mob(world, 3, name="Nuovo", vnum=v, instance_id=len(srv.mobs) + 10) if v == 50 else None)
    objs: list[Any] = []

    def new_obj(v: int) -> Any:
        if v != 60:
            raise ValueError
        o = NS(vnum=60, keywords="palla", short_description="una palla", contents=[], instance_id=len(objs))
        objs.append(o)
        return o

    srv.object_manager = NS(get_new_instance=new_obj)
    srv.zone_manager = NS(_objects_in_world=lambda: iter(objs))
    srv.zone_manager.rooms = world.rooms
    engine.new_pulse()
    cmds: list[tuple[Any, ...]] = []
    monkeypatch.setattr("pachimud.command.registry.execute_command", lambda m, name, *a: cmds.append((m.name, name, *a)))
    boss = mob(world, 1, name="Capo")
    hero = player(world, 1, name="Eroe")
    hero.player.show_room = lambda moved=False: None
    return NS(world=world, boss=boss, hero=hero, cmds=cmds, objs=objs, run=lambda *acts: engine.fire(boss, "speech", hero, "x") if boss.triggers.__setitem__(slice(None), [trig("speech", *acts)]) is None else None)


def test_mpgoto_mpat_and_mptransfer(mp: Any) -> None:
    w = mp.world
    mp.run("mpat 2 mpecho eco")
    assert mp.boss.room is w.rooms[1] and mp.hero.said == []
    spy = player(w, 2, name="Spia")
    mp.run("mpat 2 mpecho eco")
    assert spy.said == ["eco"] and mp.boss.room is w.rooms[1]
    mp.run("mptransfer $n 3")
    assert mp.hero.room is w.rooms[3]
    mp.run("mpgoto 3")
    assert mp.boss.room is w.rooms[3]
    mp.run("mpgoto 2", "mpecho dove sono ora")
    assert spy.said[-1] == "dove sono ora" and mp.hero.said == []  # l'eco va nella stanza dove il mob si e' spostato
    mp.run("mpgoto 3")
    mp.run("mpgoto 99", "mptransfer Nessuno 2")  # stanza inesistente / nessuno con quel nome: non succede nulla
    assert mp.boss.room is w.rooms[3]


def test_mpload_mob_object_and_cap(mp: Any) -> None:
    w = mp.world
    mp.run("mpload mob 50", "mpload mob 50", "mpload mob 50", "mpload mob 999", "mpload obj 60 inv", "mpload obj 60", "mpload obj 60", "mpload obj 61")
    here = [c for c in w.rooms[1].characters_present if c.name == "Nuovo"]
    assert len(here) == 2  # max_spawned = 2: il terzo non si crea
    assert len(mp.boss.inventory) == 1 and len(w.rooms[1].objects_present) == 1 and len(mp.objs) == 2


def test_mppurge_and_mpkill_and_mpforce(mp: Any) -> None:
    w = mp.world
    other = mob(w, 1, name="Servo")
    mp.hero.inventory = []
    w.rooms[1].objects_present.append(NS(keywords="spada", short_description="s"))
    mp.run("mpkill Eroe", "mpforce Servo say Obbedisco", "mpforce Eroe say no", "mpforce $i say no")
    assert mp.cmds == [("Capo", "attack", "Eroe"), ("Servo", "say", "Obbedisco")]  # niente forza su un giocatore ne' su se stesso
    mp.run("mppurge spada", "mppurge Eroe")
    assert w.rooms[1].objects_present == [] and mp.hero in w.rooms[1].characters_present  # un giocatore non si purga
    mp.run("mppurge")
    assert other not in w.rooms[1].characters_present and mp.boss in w.rooms[1].characters_present


def test_mppurge_self_stops_the_remaining_actions(mp: Any) -> None:
    mp.run("mppurge self", "say mai")
    assert mp.boss not in mp.world.rooms[1].characters_present and not any(c[1] == "say" for c in mp.cmds)


def test_mp_verbs_are_for_mobs_only() -> None:
    seen: list[str] = []
    room = NS(name="Cella", triggers=[trig("enter", "mpgoto 1")], characters_present=[NS(message=seen.append)])
    engine.new_pulse()
    assert engine.fire(room, "enter", None, room=room)  # type: ignore[arg-type]
    assert seen == []  # una stanza non ha un mob da spostare: l'azione e' scartata (e `validate` la rifiuta)


def test_mp_parse_syntax() -> None:
    from pachimud.trigger.mpcommands import parse

    assert parse("mptransfer", ["$n", "5"]) == (None, [("room", 5)])
    assert parse("mpload", ["obj", "7", "inv"]) == (None, [("object", 7)])
    for name, args in (("mptransfer", ["$n"]), ("mpgoto", ["x"]), ("mpat", ["3", "mpgoto", "4"]), ("mpload", ["mob", "1", "inv"]),
                       ("mpkill", []), ("mpforce", ["$n", "say", "x"]), ("mpforce", ["Orco", "mpkill", "x"])):
        assert parse(name, args)[0], (name, args)


# --- condizioni nuove ---


def test_time_and_night_conditions() -> None:
    weather = NS(hour=22, sun_rise=7, sun_set=18)
    ctx = engine.Ctx(None, None, "", None, None, NS(weather=weather))
    c = lambda **kw: engine.check(Condition(**kw), ctx)  # noqa: E731
    assert c(time=22) and c(time=">= 20") and not c(time="< 20") and c(is_night=True) and not c(is_night=False)
    weather.hour = 12
    assert c(is_night=False) and not c(time=22) and c(time="!= 22")
    assert not engine.check(Condition(time=3), engine.Ctx(None, None, "", None, None, None))  # senza meteo: falso


def test_fighting_effect_and_vnum_conditions(world: Any) -> None:
    m, hero = mob(world, vnum=77), player(world)
    ctx = engine.Ctx(m, hero, "", None, None)
    c = lambda **kw: engine.check(Condition(**kw), ctx)  # noqa: E731
    assert not c(is_fighting=True, who="i") and c(is_fighting=False, who="i")
    m.fighting = hero
    assert c(is_fighting=True, who="i")
    m.affects["SANCTUARY"] = 5
    assert c(has_effect="sanctuary", who="i") and not c(has_effect="BLIND", who="i")
    assert c(vnum=77, who="i") and c(vnum=">= 70", who="i") and not c(vnum=1, who="i")
    assert not c(vnum=77)  # $n e' un giocatore: nessun vnum
    assert isinstance(m, Mob)

