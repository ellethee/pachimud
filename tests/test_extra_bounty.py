"""Estensione `pachimud.extras.bounty` (manuale 9.6): assegnazione, rimozione, riscatto, spec del cacciatore, DB di prova; e, spenta, niente."""

import importlib
from collections.abc import Iterator

import sqlite3
from pathlib import Path
from fakes import NS
from typing import Any, cast

import pytest

from pachimud import registries
from pachimud.character.character import Character
from pachimud.command.registry import COMMANDS
from pachimud.database import migrate
from pachimud.extras.bounty.balance import balance
from pachimud.extras import bounty as extension_module
from pachimud.extras.bounty import service as bounty
from pachimud.spec import registry as spec_registry
from pachimud.weather import events


@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima."""
    snap = registries.snapshot()
    for name in ("commands", "specs"):
        importlib.reload(importlib.import_module(f"pachimud.extras.bounty.{name}"))
    extension_module.register()
    yield
    registries.restore(snap)


def hunter_spec(mob: Any, event: str) -> bool:
    """La spec `cacciatore_di_taglie` registrata dall'estensione (si importa solo con l'estensione accesa)."""
    return spec_registry._REGISTRY["mob"]["cacciatore_di_taglie"](mob, event)


def _world(world: Any) -> list[Any]:
    """Un mondo con due prototipi di cacciatore (livelli 20 e 50) che crea mob finti; ritorna i mob creati."""
    made: list[Any] = []

    def new(vnum: int) -> Any:
        mob = NS(vnum=vnum, name=f"cacciatore{vnum}", level=20 if vnum == 1 else 50, spec=bounty.HUNTER_SPEC, is_dead=False, room=None, is_mob=True, flags=[], ext={})
        mob.is_affected = lambda a: False
        made.append(mob)
        return mob

    world.mob_manager = NS(mobs_protos={1: NS(vnum=1, level=20, spec=bounty.HUNTER_SPEC), 2: NS(vnum=2, level=50, spec=bounty.HUNTER_SPEC),
                                        3: NS(vnum=3, level=99, spec=None)}, get_new_instance=new, mobs={})
    world.pcs, world.mobs, world.linkdead = {}, {}, {}
    return made


def _pg(world: Any, room: Any, name: str = "Bo") -> tuple[Character, list[str]]:
    said: list[str] = []
    pl = type("Pl", (), {"language": "en", "t": lambda s, k, **a: k + "".join(f" {v}" for v in a.values()), "send_message": said.append,
                         "tell": lambda s, *lines: said.extend(lines)})()
    c = Character(srv=world, name=name, hit_points_current=10, hit_points_max=10, gold=100_000, player=cast(Any, pl))
    c.room = room
    world.pcs[name] = NS(character=c)
    return c, said


def _victim(level: int = 30, **kw: Any) -> Any:
    return NS(name="Governatore", level=level, levels={"warrior": level}, flags=["protected"], is_mob=True, **kw)


def test_killing_a_protected_mob_assigns_the_closest_hunter(fake_world: Any) -> None:
    world, room, _ = fake_world
    made = _world(world)
    c, said = _pg(world, room)
    bounty.on_kill(c, _victim(45))
    assert [e["vnum"] for e in c.ext["bounty"].data["hunters"]] == [2] and c.ext["bounty"].data["hunters"][0]["amount"] == 45 * balance.bounty_per_level
    assert made[0].ext["bounty_target"] == "Bo" and made[0].room.vnum == 2 and "fight.bounty.assigned" in said[-1]
    bounty.on_kill(c, NS(name="Orco", level=5, levels={}, flags=[], is_mob=True))  # un mob qualunque: nulla
    assert len(c.ext["bounty"].data["hunters"]) == 1


def test_the_master_answers_for_a_charmed_follower(fake_world: Any) -> None:
    world, room, _ = fake_world
    _world(world)
    c, _ = _pg(world, room)
    merc = NS(is_mob=True, following=c, is_affected=lambda a: a == "CHARM")
    bounty.on_kill(merc, _victim())
    assert len(c.ext["bounty"].data["hunters"]) == 1
    stray = NS(is_mob=True, following=c, is_affected=lambda a: False)
    bounty.on_kill(stray, _victim())  # non e' un suo seguace: nessuna responsabilita'
    assert len(c.ext["bounty"].data["hunters"]) == 1


def test_killing_your_own_hunter_clears_it_but_a_follower_does_not(fake_world: Any) -> None:
    world, room, _ = fake_world
    made = _world(world)
    c, _ = _pg(world, room)
    bounty.on_kill(c, _victim(20))
    bounty.on_kill(c, _victim(20))
    first, second = made[0], made[1]
    merc = NS(is_mob=True, following=c, is_affected=lambda a: a == "CHARM")
    bounty.on_kill(merc, first)
    assert len(c.ext["bounty"].data["hunters"]) == 2 and c.ext["bounty"].data["cleared"] == 0  # solo il ricercato puo' togliersi il cacciatore
    first.is_dead = True
    bounty.on_kill(c, first)
    assert [e["id"] for e in c.ext["bounty"].data["hunters"]] == [2] and c.ext["bounty"].data["cleared"] == 1  # gli altri continuano
    assert second.ext["bounty_id"] == 2


def test_killing_a_hunter_of_someone_else_calls_the_colleagues(fake_world: Any) -> None:
    world, room, _ = fake_world
    made = _world(world)
    other, _ = _pg(world, room, "Altro")
    c, _ = _pg(world, room)
    bounty.on_kill(other, _victim(20))
    bounty.on_kill(c, made[0])
    assert len(c.ext["bounty"].data["hunters"]) == 1 and c.ext["bounty"].data["hunters"][0]["amount"] == balance.revenge_level * balance.bounty_per_level


def test_dying_by_the_hunter_removes_that_bounty_only(fake_world: Any) -> None:
    world, room, _ = fake_world
    made = _world(world)
    c, _ = _pg(world, room)
    bounty.on_kill(c, _victim(20))
    bounty.on_kill(c, _victim(20))
    bounty.on_death(c, made[0])
    assert [e["id"] for e in c.ext["bounty"].data["hunters"]] == [2]
    bounty.on_death(c, NS(name="Orco"))  # un altro assassino: niente
    assert len(c.ext["bounty"].data["hunters"]) == 1


def test_hunters_lists_the_live_hunter_by_name(fake_world: Any) -> None:
    """`hunters` con un cacciatore vivo in gioco: il suo id sta in `mob.ext`, non e' un attributo del mob."""
    world, room, _ = fake_world
    made = _world(world)
    c, said = _pg(world, room)
    bounty.on_kill(c, _victim(20))
    world.mobs = {1: made[0]}
    room.spec = "guarnigione"
    COMMANDS["hunters"](c)
    assert made[0].name in said[-1]


def test_ransom_and_hunters_need_the_garrison(fake_world: Any) -> None:
    world, room, _ = fake_world
    made = _world(world)
    c, said = _pg(world, room)
    bounty.on_kill(c, _victim(20))
    made[0].is_dead = True  # niente da far sparire davvero: il mob e' finto
    COMMANDS["ransom"](c)
    assert said[-1].startswith("commands.bounty.errors.not_here")
    room.spec = "guarnigione"
    c.gold = 5
    COMMANDS["ransom"](c)
    assert said[-1].startswith("commands.bounty.ransom.not_enough") and c.ext["bounty"].data["hunters"]
    c.gold = 50_000
    made[0].is_dead = False
    made[0].ext["bounty_id"] = 1
    COMMANDS["hunters"](c)
    assert c.gold == 50_000 - balance.hunters_fee and "commands.bounty.hunters.header" in said[-2]
    made[0].is_dead = True
    COMMANDS["ransom"](c)
    assert c.gold == 50_000 - balance.hunters_fee - 20_000 and c.ext["bounty"].data["hunters"] == []
    COMMANDS["ransom"](c)
    assert said[-1].startswith("commands.bounty.ransom.none")


def test_the_hunter_spec_attacks_walks_and_leaves(fake_world: Any, monkeypatch: Any) -> None:
    world, room, other = fake_world
    made = _world(world)
    c, _ = _pg(world, room)
    bounty.on_kill(c, _victim(20))
    hunter = made[0]
    hunter.srv, hunter.room = world, other
    hits: list[Any] = []
    monkeypatch.setattr("pachimud.fight.combat.hit", lambda a, b, *r: hits.append((a, b)))
    monkeypatch.setattr("pachimud.extras.bounty.specs.find_path", lambda *a, **k: None)
    room.flags, other.flags = [], []
    assert not hunter_spec(hunter, "pulse") and not hits  # nessuna strada: aspetta
    hunter.room = room
    assert hunter_spec(hunter, "pulse") and hits == [(hunter, c)]
    room.flags = ["PEACEFUL"]  # nella stanza della pace non si combatte
    hits.clear()
    assert not hunter_spec(hunter, "pulse") and not hits
    vanished: list[Any] = []
    monkeypatch.setattr("pachimud.extras.bounty.specs.vanish", vanished.append)
    c.ext["bounty"].data["hunters"].clear()  # taglia pagata: se ne va
    assert hunter_spec(hunter, "pulse") and vanished == [hunter]


def test_bounty_table_is_created_by_init(tmp_path: Path) -> None:
    url = f"sqlite+aiosqlite:///{tmp_path / 'b.db'}"
    migrate.init(url)
    con = sqlite3.connect(tmp_path / "b.db")
    assert "data" in {r[1] for r in con.execute("pragma table_info(ext_bounty)")}
    con.close()


def test_off_there_are_no_commands_specs_or_listeners() -> None:
    """Spenta (registri azzerati dal modulo): niente comandi, niente spec, niente ascoltatori; gli eventi di gioco non danno errore."""
    registries.unregister_module("pachimud.extras.bounty")
    assert "ransom" not in COMMANDS and "hunters" not in COMMANDS
    assert "cacciatore_di_taglie" not in spec_registry._REGISTRY["mob"] and "guarnigione" not in spec_registry._REGISTRY["room"]
    assert not [f for ls in events._listeners.values() for f in ls if f.__module__.startswith("pachimud.extras.bounty")]
    events.emit("kill", NS(), NS())
    events.emit("death", NS(), None)
    events.emit("login", NS())
