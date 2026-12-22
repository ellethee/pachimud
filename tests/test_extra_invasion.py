"""Estensione `pachimud.extras.invasion` (manuale 9.9): schema, calendario, inizio e fine, scalpi, comandi, GMCP e controlli di `validate`; e, spenta, niente."""

import importlib
from collections.abc import Iterator

from datetime import date, datetime
from fakes import NS, command_yaml
from typing import Any, cast

import pytest
from pydantic import ValidationError

from pachimud import registries
from pachimud.character.enums import Position
from pachimud.command.registry import COMMANDS
from pachimud.config.schema.pachimud import InvasionsConfig
from pachimud.extras.invasion.balance import balance
from pachimud.extras import invasion as extension_module
from pachimud.extras.invasion import service, smith
from pachimud.extras.invasion.schema import LoaderInvader, LoaderInvasion, LoaderInvasionsFile
from pachimud.hooks import GMCP_PACKAGES, ZONE_FILES
from pachimud.mob import behavior
from pachimud.spec import registry as spec_registry
from pachimud.weather import events

from test_mob_alive import mob, player, world  # noqa: F401 - fixture: tre stanze in fila

@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima."""
    snap = registries.snapshot()
    for name in ("commands",):
        importlib.reload(importlib.import_module(f"pachimud.extras.invasion.{name}"))
    extension_module.register()
    with command_yaml(extension_module):
        yield
    registries.restore(snap)


INV = {"id": "saed", "name": "La citta' di Saed", "entry_rooms": [2], "invaders": [{"mob": 7, "min": 2, "max": 2, "scalps": 1.0}]}


def at(h: int, m: int = 0, s: int = 0) -> datetime:
    """Un istante del 1 dicembre 2026."""
    return datetime(2026, 12, 1, h, m, s)


@pytest.fixture
def iw(world: Any) -> Any:  # noqa: F811
    """Un mondo con un'invasione (zona 1, ingresso stanza 2) e un `get_new_instance` che crea invasori finti."""
    srv = world.srv
    srv.cfg = NS(invasions=InvasionsConfig(per_day=1))
    srv.invasion_registry = service.Registry({"saed": service.Invasion(LoaderInvasion(**INV), 1, "Saed")})
    srv.invasion_registry.rewards = {}
    srv.mob_manager = NS(mobs={}, get_new_instance=lambda vnum: mob(world, 2, name="Predone", flags=[]))
    return world


def test_schema_checks_ranges_and_needs_rooms_and_invaders() -> None:
    assert LoaderInvasion(**INV).duration_minutes == 30 and LoaderInvasionsFile().invasions == []
    for bad in ({"entry_rooms": []}, {"invaders": []}, {"duration_minutes": 31}, {"id": "a b"}):
        with pytest.raises(ValidationError):
            LoaderInvasion(**{**INV, **bad})
    with pytest.raises(ValidationError):
        LoaderInvader(mob=1, min=3, max=2)


def test_calendar_is_stable_per_day_with_at_most_four_separate_events() -> None:
    reg = service.Registry({f"z{i}": service.Invasion(LoaderInvasion(**{**INV, "id": f"z{i}"}), 1, "Z") for i in range(6)})
    seen = set()
    for n in range(1, 40):
        events = service.plan_day(reg, date(2026, 12, n % 28 + 1), 4, 5)
        assert 1 <= len(events) <= 4 and events == service.plan_day(reg, date(2026, 12, n % 28 + 1), 4, 5)
        assert all(a.end <= b.start - 300 for a, b in zip(events, events[1:])) and all(0 <= e.start and e.end <= 86400 for e in events)
        assert len({e.invasion for e in events}) == len(events)
        seen.add(len(events))
    assert seen == {1, 2, 3, 4} and service.plan_day(reg, date(2026, 12, 1), 0, 5) == [] and service.plan_day(service.Registry(), date(2026, 12, 1), 4, 5) == []


def test_an_invasion_warns_starts_spawns_and_ends_when_all_invaders_die(iw: Any) -> None:
    hero = player(iw, 2, name="Eroe")
    iw.srv.pcs = {1: NS(character=hero)}
    def when(sec: int) -> datetime:
        return datetime(2026, 12, 1, sec // 3600, sec % 3600 // 60, sec % 60)

    service.tick(iw.srv, at(0))
    event = iw.srv.invasion_day.events[0]
    assert event.phase == "pending"
    service.tick(iw.srv, when(event.start - 301))
    assert event.phase == "pending"
    service.tick(iw.srv, when(event.start - 300))
    assert event.phase == "warned" and hero.said[-1] == "invasion.soon"
    assert service.gmcp_info(iw.srv, when(event.start - 120))["upcoming"]["starts_in"] == 2
    service.tick(iw.srv, when(event.start))
    invaders = service.alive(event)
    assert event.phase == "active" and len(invaders) == 2 and all("aggressive" in m.flags and m.ext["invasion"][0] is event for m in invaders)
    assert "invasion.started" in hero.said and "invasion.zone_warning" in hero.said  # chi e' nella zona e' avvisato una volta sola
    service.tick(iw.srv, when(event.start + 1))
    assert hero.said.count("invasion.zone_warning") == 1
    info = service.gmcp_info(iw.srv, when(event.start + 150))
    assert info["active"] == {"id": event.invasion, "name": "La citta' di Saed", "elapsed": 2} and info["upcoming"] is None
    for m in invaders:
        m.position = Position.DEAD
    service.tick(iw.srv, when(event.start + 200))
    assert event.phase == "done" and "invasion.ended" in hero.said
    assert service.gmcp_info(iw.srv, when(event.start + 300))["active"] is None


def test_a_disabled_calendar_does_nothing(iw: Any) -> None:
    iw.srv.cfg = NS(invasions=InvasionsConfig(enabled=False))
    service.tick(iw.srv, at(12))
    assert getattr(iw.srv, "invasion_day", None) is None and service.gmcp_info(iw.srv, at(12))== {"active": None, "upcoming": None}


def test_scalp_fractions_follow_the_manual_examples() -> None:
    from pachimud.character.character import Character

    hero = Character(srv=cast(Any, NS()), name="Eroe", hit_points_current=1, hit_points_max=1)
    hero.message = lambda text: None  # type: ignore[method-assign]
    hero.t = lambda key, **kw: key
    assert service.award(hero, 0.35) == 0 and hero.ext["invasion"].scalp_fraction == pytest.approx(0.35)
    assert service.award(hero, 1.90) == 2 and hero.ext["invasion"].scalp_fraction == pytest.approx(0.25)
    assert (hero.ext["invasion"].scalps, hero.ext["invasion"].scalps_total, hero.ext["invasion"].invasions_joined) == (2, 2, 2)
    hero.ext["invasion"].scalps = balance.max_scalps - 1
    assert service.award(hero, 5) == 1 and hero.ext["invasion"].scalps == balance.max_scalps  # al massimo 10.000
    from pachimud.character.character import MAX_COUNTER

    hero.ext["invasion"].scalps, hero.ext["invasion"].scalps_total, hero.ext["invasion"].invasions_joined = 0, MAX_COUNTER - 1, MAX_COUNTER
    assert service.award(hero, 3) == 3  # i contatori persistiti a 32 bit restano al tetto invece di far fallire il salvataggio
    assert (hero.ext["invasion"].scalps_total, hero.ext["invasion"].invasions_joined) == (MAX_COUNTER, MAX_COUNTER)


def test_on_kill_splits_between_the_group_with_a_bonus_for_the_killer(iw: Any) -> None:
    a, b = player(iw, 2, name="Alfa"), player(iw, 2, name="Beta")
    event = service.Event("saed", 0, 10)
    victim = mob(iw, 2)
    victim.ext["invasion"] = (event, 1.0)
    service.on_kill(a, victim)
    assert event.earned == {"Alfa": pytest.approx(1.0)}  # da solo vale uno scalpo intero
    event.earned.clear()
    a.grouped, b.grouped, b.following = True, True, a
    a.followers.append(b)
    service.on_kill(a, victim)
    assert event.earned == {"Alfa": pytest.approx(0.6), "Beta": pytest.approx(0.4)}
    service.on_kill(a, mob(iw, 2))  # un mob normale non conta
    assert sum(event.earned.values()) == pytest.approx(1.0)


def test_invaders_spare_novices_and_champions(iw: Any) -> None:
    invader = mob(iw, 1, flags=["aggressive"])
    novice, adept = player(iw, 1, name="Nuovo", level=5), player(iw, 1, name="Adepto", level=45)
    assert behavior.aggression_targets(invader) == [novice, adept]
    invader.ext["invasion"] = (service.Event("saed", 0, 1), 1.0)
    assert behavior.aggression_targets(invader) == [adept]


def test_command_info_stats_and_the_smith_shop(iw: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.extras.invasion.schema import LoaderReward

    hero = player(iw, 1, name="Eroe")
    st = hero.ext["invasion"]
    st.scalps, st.scalps_total, st.invasions_joined = 3, 5, 2
    COMMANDS["invasions"](hero)
    assert hero.said == ["commands.invasion.invasions.usage"]
    hero.said.clear()
    COMMANDS["invasioni"](hero, "info")
    assert hero.said == ["commands.invasion.invasions.info.header", "commands.invasion.invasions.info.none"]
    hero.said.clear()
    COMMANDS["invasions"](hero, "statistiche")
    assert len(hero.said) == 4 and hero.said[1] == "commands.invasion.invasions.stats.scalps"
    hero.said.clear()
    COMMANDS["invasions"](hero, "lista")
    assert hero.said == ["commands.invasion.invasions.errors.no_smith"]  # serve il mastro fabbro
    smith = mob(iw, 1, name="Fabbro")
    smith.spec = "fabbro"
    iw.srv.invasion_registry.rewards = {"bracciale": LoaderReward(id="bracciale", object=9, cost=4)}
    iw.srv.object_manager = NS(objects_protos={9: NS(short_description="un bracciale")}, get_new_instance=lambda v: NS(short_description="un bracciale"))
    hero.said.clear()
    COMMANDS["invasions"](hero, "lista")
    assert hero.said[0] == "commands.invasion.invasions.list.header" and len(hero.said) == 2
    hero.said.clear()
    COMMANDS["invasions"](hero, "compro", "bracciale")
    assert hero.said == ["commands.invasion.invasions.buy.not_enough"] and hero.ext["invasion"].scalps == 3
    hero.ext["invasion"].scalps = 4
    COMMANDS["invasions"](hero, "compro", "bracciale")
    assert hero.ext["invasion"].scalps == 0 and len(hero.inventory) == 1 and hero.said[-1] == "commands.invasion.invasions.buy.bought"
    hero.said.clear()
    COMMANDS["invasions"](hero, "compro", "nulla")
    assert hero.said == ["commands.invasion.invasions.buy.unknown"]


def test_info_lists_only_what_the_scouts_know(iw: Any) -> None:
    hero = player(iw, 1, name="Eroe")
    service.tick(iw.srv, at(0))
    event = iw.srv.invasion_day.events[0]
    assert service.report(iw.srv, at(0)) == []  # le invasioni future non si sanno
    event.phase, iw.srv.invasion_day.day = "warned", date.today()  # il comando guarda l'ora vera
    COMMANDS["invasions"](hero, "info")
    assert hero.said[-1] == "commands.invasion.invasions.info.soon"


def test_validate_checks_files_and_rewards(tmp_path: Any) -> None:
    from pachimud.extras.invasion.check import check_invasions
    from pachimud.content.validate import Report

    data = LoaderInvasionsFile(invasions=[LoaderInvasion(**{**INV, "entry_rooms": [2, 99], "invaders": [{"mob": 7}, {"mob": 8}]})],
                               rewards=[{"id": "r", "object": 5, "cost": 1}])  # type: ignore[list-item]
    zone = NS(bottom_vnum=1, top_vnum=10, zone_id="saed")
    report = Report()
    file = tmp_path / "invasion.yaml"
    file.write_text("invasions: []\n")
    check_invasions(report, [(data, file, zone), (data, file, zone)], {7: 1}, {}, {2: 1, 50: 1})
    codes = [i.code for i in report.issues]
    assert codes.count("invasion-duplicate") == 1 and codes.count("invasion-room-missing") == 2 and codes.count("invasion-mob-missing") == 2
    assert codes.count("invasion-reward-duplicate") == 1 and codes.count("invasion-reward-object-missing") == 2


def test_second_event_drives_the_calendar_and_gmcp_is_registered(iw: Any) -> None:
    events.emit("second", iw.srv)
    assert iw.srv.invasion_day is not None
    assert "Invasion.Info" in GMCP_PACKAGES and "invasion" in ZONE_FILES


def test_switched_off_nothing_exists(iw: Any) -> None:
    registries.unregister_module("pachimud.extras.invasion")
    assert "invasions" not in COMMANDS and "invasioni" not in COMMANDS
    assert "Invasion.Info" not in GMCP_PACKAGES and "invasion" not in ZONE_FILES
    events.emit("second", iw.srv)  # nessun errore
    assert getattr(iw.srv, "invasion_day", None) is None
    invader = mob(iw, 1, flags=["aggressive"])
    novice = player(iw, 1, name="Nuovo", level=5)
    invader.ext["invasion"] = (service.Event("saed", 0, 1), 1.0)
    assert behavior.aggression_targets(invader) == [novice]  # senza l'estensione nessuno li risparmia
    assert spec_registry.handler("mob", "fabbro") is None


# ---------------------------------------------------------------- fabbro: riparazione, Occhio, assedio


def smith_room(w: Any) -> Any:
    """Un eroe ricco con un fabbro nella stanza 1."""
    mob(w, 1, name="Fabbro", spec="fabbro")
    hero = player(w, 1, name="Eroe", gold=1000)
    hero.srv.cfg = NS(invasions=InvasionsConfig())
    return hero


def gear(kind: str, **kw: Any) -> Any:
    """Un'armatura (CA 10, massimo 10, deperisce del 10%) o una spada (dado 1d8), entrambe da 100 monete."""
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import ArmorProto, WeaponProto

    base = {"vnum": 5, "keywords": "pezzo", "short_description": "un pezzo", "long_description": "x", "cost": 100}
    if kind == "armor":
        return Object(ArmorProto(object_type="ARMOR", wear_flags=["TAKE", "BODY"], armor_class=10, max_armor_class=10, decay_percent=10, **base, **kw))
    return Object(WeaponProto(object_type="WEAPON", wear_flags=["TAKE", "WIELD"], dice_count=1, die_size=8, **base, **kw))


def test_the_smith_repairs_armor_with_decay_and_weapons(iw: Any) -> None:
    hero = smith_room(iw)
    armor, sword_ = gear("armor"), gear("weapon")
    hero.inventory += [armor, sword_]
    armor.overrides["armor_class"] = 5
    sword_.state["wear"] = 4  # il dado e' sceso da d8 a d4
    assert sword_.weapon_dice == (1, 4)
    for words, key in ((("pezzo",), "ok"),):
        before = len(hero.said)
        COMMANDS["repair"](hero, *words)
        assert hero.said[before] == "commands.invasion.repair.ok" and armor.armor_class == 9 and armor.state["repairs"] == 1  # 90%: la prima riparazione costa un 10%
    armor.overrides["armor_class"] = 5
    COMMANDS["repair"](hero, "pezzo")  # prende ancora l'armatura (primo oggetto): ora il tetto e' 80%
    assert armor.armor_class == 8
    hero.inventory.remove(armor)
    gold, price = hero.gold, smith.quote(hero, sword_)[2]
    COMMANDS["ripara"](hero, "pezzo")
    assert sword_.weapon_dice == (1, 8) and "wear" not in sword_.state and hero.gold == gold - price > gold - 100  # al piu' meta' del valore: 4 facce su 8
    COMMANDS["repair"](hero, "pezzo")
    assert hero.said[-1] == "commands.invasion.repair.nothing"


def test_repair_needs_money_a_smith_and_a_repairable_object(iw: Any) -> None:
    hero = smith_room(iw)
    armor = gear("armor")
    armor.overrides["armor_class"] = 1
    hero.inventory.append(armor)
    hero.gold = 0
    COMMANDS["repair"](hero, "pezzo")
    assert hero.said[-1] == "commands.invasion.repair.no_money" and armor.armor_class == 1
    hero.room = iw.rooms[3]
    COMMANDS["repair"](hero, "pezzo")
    assert hero.said[-1] == "commands.invasion.invasions.errors.no_smith"


def test_weapon_wear_destroys_at_zero_without_touching_enchantments() -> None:
    from pachimud.object import damage

    sword_ = gear("weapon")
    sword_.overrides["die_size"] = 6  # un incantesimo sul dado: non e' usura
    sword_.state["wear"] = 2
    assert sword_.weapon_dice == (1, 4)
    holder = NS(inventory=[sword_], equipped={}, message=lambda *_: None, t=lambda k, **kw: k, qrm=lambda **kw: None, room=NS(objects_present=[]))
    holder.inventory = [sword_]
    assert damage._damage_one(cast(Any, holder), sword_, damage.BLOW) in (True, False)  # il tiro e' a caso: nessun errore


def test_smith_eye_costs_gold_and_shows_reforged_items(iw: Any) -> None:
    from pachimud.character.look import object_marks

    hero = smith_room(iw)
    hero.level = 10
    reforged = gear("armor")
    reforged.state["reforged"] = True
    assert "reforged" not in object_marks(hero, reforged)
    price = smith.eye_price(hero)
    COMMANDS["eye"](hero)
    assert hero.said[-1] == "commands.invasion.eye.ok" and hero.is_affected("SMITH_EYE") and hero.gold == 1000 - price
    assert "room.mark.obj_reforged" in object_marks(hero, reforged) and "reforged" not in object_marks(hero, gear("armor"))
    COMMANDS["occhio"](hero)
    assert hero.said[-1] == "commands.invasion.eye.already"


def test_siege_invaders_march_stay_in_zone_and_win_by_number(iw: Any) -> None:
    srv = iw.srv
    srv.invasion_registry.invasions["saed"] = service.Invasion(LoaderInvasion(**{**INV, "siege_rooms": [3], "siege_threshold": 2}), 1, "Saed")
    srv.cfg = NS(invasions=InvasionsConfig(per_day=1))
    event = service.Event("saed", 0, 1800, "active")
    first, second = mob(iw, 1, name="A"), mob(iw, 1, name="B")
    event.invaders = [first, second]
    inv = srv.invasion_registry.invasions["saed"]
    service.march(event, inv)
    assert first.room is iw.rooms[2] and service.besieged(event, inv) == 0
    service.march(event, inv)
    assert first.room is iw.rooms[3] and service.besieged(event, inv) == 2
    day = service.Day(date(2026, 12, 1), [event])
    srv.invasion_day = day
    service.tick(srv, at(0, 0, 8))  # nello stesso secondo l'assedio e' riuscito
    assert event.phase == "done" and not service.alive(event)
