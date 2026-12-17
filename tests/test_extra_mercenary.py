"""Estensione `pachimud.extras.mercenary` (manuale 9.3): elenco, `assoldo`, limiti, paga a ogni ora-mud e `congedo`; e, spenta, niente."""

import importlib
from collections.abc import Iterator

from fakes import NS, command_yaml
from typing import Any

import pytest

from pachimud import registries, spec
from pachimud.command.registry import COMMANDS
from pachimud.extras.mercenary.balance import balance
from pachimud.extras import mercenary
from pachimud.extras.mercenary import service
from pachimud.extras.mercenary.schema import MercenaryProto
from pachimud.mob.schema.extra_fields import MOB_FIELDS
from pachimud.mob.schema.loader_mob import LoaderMob

from test_mob_alive import mob as make_mob, player as make_player, world  # noqa: F401 - fixture: tre stanze in fila


def load_extension() -> None:
    """Registra l'estensione come fa il caricatore (`register()`); i moduli gia' importati si rieseguono per rifare i decoratori."""
    for name in ("commands", "specs"):
        importlib.reload(importlib.import_module(f"pachimud.extras.mercenary.{name}"))
    mercenary.register()


@pytest.fixture
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima (spenta)."""
    snap = registries.snapshot()
    load_extension()
    with command_yaml(mercenary):
        yield
    registries.restore(snap)


def say(ch: Any, *words: str) -> list[str]:
    """Esegue un comando del registro e ritorna i messaggi nuovi."""
    before = len(ch.said)
    COMMANDS[words[0]](ch, *words[1:])
    return ch.said[before:]


def merc(world: Any, name: str, cost: int = 10) -> Any:
    """Un mercenario in agenzia (stanza 1)."""
    m = make_mob(world, 1, name=name, ext={"mercenary": MercenaryProto(cost=cost)})
    m.keywords = name.lower()
    m.short_description = name
    return m


@pytest.fixture
def mw(world: Any, extension: None) -> Any:  # noqa: F811
    """L'agenzia in stanza 1: un agente, due mercenari e un eroe ricco (Carisma 14: seguaci per 3, quindi al massimo 2 mercenari)."""
    agent = make_mob(world, 1, name="Agente", spec="agente_mercenari")
    hero = make_player(world, 1, name="Eroe", charisma=14, gold=1000)
    hero.set_class_level("warrior", 5)
    world.srv.pcs = {1: NS(character=hero)}
    world.srv.mob_manager = NS(mobs=world.srv.mobs)
    world.srv.ability_tables.chr_followers = [3] * 30
    return NS(world=world, agent=agent, hero=hero, a=merc(world, "Aldo"), b=merc(world, "Bruno", 20), c=merc(world, "Carlo"))


def test_the_agent_lists_available_mercenaries(mw: Any) -> None:
    before = len(mw.hero.said)
    assert spec.run("mob", mw.agent, "command", who=mw.hero, name="list", args=[])
    assert len(mw.hero.said) - before == 1 + 3  # intestazione e tre mercenari
    assert spec.status("mob", "agente_mercenari") == "implemented"


def test_hire_pays_first_hour_plus_two_hours_of_fee(mw: Any) -> None:
    hero = mw.hero
    assert say(hero, "assoldo", "aldo")[-1] == "commands.mercenary.hire.hired" and hero.gold == 970
    a = mw.a
    assert a.following is hero and a.is_affected("CHARM") and service.hired_state(a) == {"owner": "Eroe", "hours": 0, "cost": 10}
    assert say(hero, "hire", "aldo") == ["commands.mercenary.hire.no_such"]  # non e' piu' in agenzia


def test_limits_money_agency_and_online_players(mw: Any) -> None:
    hero = mw.hero
    hero.gold = 29
    assert say(hero, "assoldo", "aldo") == ["commands.mercenary.hire.no_money"]
    hero.gold = 1000
    say(hero, "assoldo", "aldo")
    say(hero, "assoldo", "bruno")
    assert service.max_mercenaries(hero) == 2
    assert say(hero, "assoldo", "carlo") == ["commands.mercenary.hire.too_many"]
    hero.room = mw.world.rooms[2]
    assert say(hero, "assoldo", "carlo") == ["commands.mercenary.hire.no_agency"]
    hero.room = mw.world.rooms[1]
    mw.world.srv.pcs = {i: NS(character=make_player(mw.world, 1, name=f"P{i}")) for i in range(7)} | {99: NS(character=hero)}
    assert say(hero, "assoldo", "carlo") == ["commands.mercenary.hire.too_many_players"]


def test_a_single_follower_means_a_single_mercenary(mw: Any) -> None:
    mw.world.srv.ability_tables.chr_followers = [1] * 30
    assert service.max_mercenaries(mw.hero) == 1
    mw.world.srv.ability_tables.chr_followers = [8] * 30
    assert service.max_mercenaries(mw.hero) == 4


def test_each_mud_hour_costs_and_service_ends_after_100(mw: Any) -> None:
    hero = mw.hero
    say(hero, "assoldo", "aldo")
    gold = hero.gold
    service.hour(mw.world.srv)
    assert hero.gold == gold - 10 and (service.hired_state(mw.a) or {})["hours"] == 1
    (service.hired_state(mw.a) or {})["hours"] = balance.max_hours - 1
    service.hour(mw.world.srv)
    assert mw.a not in mw.world.rooms[1].characters_present and "mercenary.left.expired" in hero.said


def test_no_money_or_absent_owner_makes_him_leave(mw: Any) -> None:
    hero = mw.hero
    say(hero, "assoldo", "aldo")
    hero.gold = 5
    service.hour(mw.world.srv)
    assert mw.a not in mw.world.rooms[1].characters_present and "mercenary.left.no_money" in hero.said
    say(make_player(mw.world, 1, name="X"), "dismiss", "x")  # nessun mercenario: nessun errore
    hero.gold = 1000
    say(hero, "assoldo", "bruno")
    mw.world.srv.pcs = {}
    service.hour(mw.world.srv)
    assert mw.b not in mw.world.rooms[1].characters_present


def test_dismiss_fires_a_mercenary(mw: Any) -> None:
    hero = mw.hero
    say(hero, "assoldo", "aldo")
    assert say(hero, "congedo", "zzz") == ["commands.mercenary.dismiss.no_such"]
    assert say(hero, "congedo", "aldo") == ["commands.mercenary.dismiss.done"] and mw.a not in mw.world.rooms[1].characters_present


def test_without_the_extension_there_is_nothing(world: Any) -> None:
    """Spenta: nessun comando, nessuna spec, il campo `mercenary` del mob non e' validato (resta un dato grezzo) e l'ora-mud non fa nulla."""
    snap = registries.snapshot()  # un altro test puo' aver acceso l'estensione (registri globali): la si spegne qui
    registries.unregister_module("pachimud.extras.mercenary")
    try:
        _check_off(world)
    finally:
        registries.restore(snap)


def _check_off(world: Any) -> None:
    """Le verifiche a estensione spenta."""
    assert "hire" not in COMMANDS and "assoldo" not in COMMANDS and "mercenary" not in MOB_FIELDS and "agency" not in MOB_FIELDS
    assert spec.status("mob", "agente_mercenari") != "implemented"
    proto = LoaderMob.model_validate({"vnum": 1, "keywords": "x", "short_description": "x", "long_description": "x", "detailed_description": "x", "level": 1, "thac0": 1, "armor_class": 1, "hp_dice": "1d1+1", "damage_dice": "1d1+1", "mercenary": {"cost": 5}})
    assert proto.model_extra == {"mercenary": {"cost": 5}}
    from pachimud.weather import emit

    emit("hour", world.srv)  # nessun ascoltatore: nessun errore


def test_the_extension_validates_the_mob_field(extension: None) -> None:
    """Accesa: `mercenary:` e' un `MercenaryProto` (un costo non valido e' un errore) e arriva in `Mob.ext`."""
    from pachimud.mob.mob import Mob

    base = {"vnum": 1, "keywords": "x", "short_description": "x", "long_description": "x", "detailed_description": "x", "level": 1, "thac0": 1, "armor_class": 1, "hp_dice": "1d1+1", "damage_dice": "1d1+1"}
    proto = LoaderMob.model_validate({**base, "mercenary": {"cost": 5}})
    assert proto.model_extra == {"mercenary": MercenaryProto(cost=5)}
    assert Mob.from_proto(proto).ext["mercenary"].cost == 5
    with pytest.raises(ValueError):
        LoaderMob.model_validate({**base, "mercenary": {"cost": 0}})


def agency(world: Any, **kw: Any) -> Any:
    """L'agente con `agency:` (pool dei vnum 7 e 8) e un `mob_manager` che li istanzia fuori dalla stanza; ritorna `(agente, generate)`."""
    from pachimud.extras.mercenary.schema import AgencyProto
    from pachimud.mob.mob import Mob

    def get_new_instance(vnum: int) -> Any:
        if vnum not in (7, 8):
            return None
        m = Mob(srv=world.srv, name=f"Merc{vnum}", keywords=f"merc{vnum}", short_description=f"Merc{vnum}", is_mob=True, flags=["aggressive"],
                hit_points_current=50, hit_points_max=50, level=1)
        m.room = world.rooms[3]  # fuori dall'agenzia (il mondo di prova non ha la stanza vuota)
        world.srv.mobs[len(world.srv.mobs) + 1] = m
        return m

    world.srv.mob_manager = NS(mobs=world.srv.mobs, get_new_instance=get_new_instance)
    return make_mob(world, 1, name="Agente", spec="agente_mercenari", ext={"agency": AgencyProto(pool=[7, 8, 99], slots=2, rotate_hours=3, **kw)})


def generated(world: Any) -> list[Any]:
    """I mercenari generati ancora in agenzia."""
    return [m for m in world.rooms[1].characters_present if getattr(m, "ext", {}).get(service.GENERATED)]


def test_rotation_generates_better_cheaper_by_level_mercenaries(world: Any, extension: None) -> None:
    hero = make_player(world, 1, name="Eroe", gold=1000)
    hero.set_class_level("warrior", 20)
    world.srv.pcs = {1: NS(character=hero)}
    agent = agency(world)
    service.hour(world.srv)
    mercs = generated(world)
    assert len(mercs) == 2 and all(m.level == 22 and m.ext["mercenary"].cost == 44 and "sentinel" in m.flags and "aggressive" not in m.flags for m in mercs)
    assert agent.ext[service.AGENCY_HOURS] == 1
    assert say(hero, "mercenari") == ["mercenary.mine.none", "mercenary.list.header", "mercenary.list.line", "mercenary.list.line"]  # all'agenzia: anche i disponibili
    say(hero, "assoldo", mercs[0].keywords)
    assert hero.gold == 1000 - 44 * 3 and service.hired_state(mercs[0])
    kept = mercs[0]
    others = [m for m in generated(world) if m is not kept]
    service.hour(world.srv)
    service.hour(world.srv)
    assert [m for m in generated(world) if m is not kept] == others  # ore 1 e 2: nessuna rotazione
    service.hour(world.srv)  # ora 3: i non assoldati cambiano, l'assoldato resta
    assert kept in world.rooms[1].characters_present and not any(o in generated(world) for o in others)
    assert len([m for m in generated(world) if not service.hired_state(m)]) == 2


def test_no_rotation_without_players_and_mine_list(world: Any, extension: None) -> None:
    agent = agency(world)
    world.srv.pcs = {}
    service.hour(world.srv)
    assert not generated(world) and service.AGENCY_HOURS not in agent.ext  # nessuno online: si riprova all'ora dopo
    hero = make_player(world, 2, name="Eroe")
    assert say(hero, "mercenari") == ["mercenary.mine.none"]  # non e' all'agenzia: solo i suoi (nessuno)


def test_agency_field_is_validated(extension: None) -> None:
    """`agency:` e' un `AgencyProto`: serve un pool non vuoto."""
    from pachimud.extras.mercenary.schema import AgencyProto

    base = {"vnum": 1, "keywords": "x", "short_description": "x", "long_description": "x", "detailed_description": "x", "level": 1, "thac0": 1, "armor_class": 1, "hp_dice": "1d1+1", "damage_dice": "1d1+1"}
    assert LoaderMob.model_validate({**base, "agency": {"pool": [5]}}).model_extra == {"agency": AgencyProto(pool=[5])}
    with pytest.raises(ValueError):
        LoaderMob.model_validate({**base, "agency": {"pool": []}})
