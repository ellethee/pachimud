"""Cavalcature personali e stalle (manuale 9.4): acquisto, box, richiamo, nome, colore, sacrificio, morte, `lego` e ordini."""

from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud import spec
from pachimud.command.registry import COMMANDS
from pachimud.mount import personal
from pachimud.mount.schema import StableProto

from test_mob_alive import mob as make_mob, player as make_player, world  # noqa: F401 - fixture: tre stanze in fila

STABLE = {"mounts": [{"mob": 61, "price": 100}], "min_ride": 86, "quest": "finimenti", "name_cost": 5, "color_cost": 7}


@pytest.fixture
def sw(world: Any, monkeypatch: pytest.MonkeyPatch) -> Any:  # noqa: F811
    """Uno stalliere in stanza 1, un destriero (vnum 61) come prototipo e un eroe che sa cavalcare e ha fatto la quest."""
    srv = world.srv
    clock = NS(t=1_000_000.0)
    monkeypatch.setattr(personal, "now", lambda: clock.t)
    srv.mob_manager = NS(mobs=srv.mobs, mobs_protos={61: NS(short_description="un destriero", keywords="destriero cavallo", level=10)},
                         get_new_instance=lambda v: horse_mob(world, "Destriero", "destriero cavallo", vnum=v))
    keeper = make_mob(world, 1, name="Filbir", spec="stalliere", stable=StableProto.model_validate(STABLE))
    hero = make_player(world, 1, name="Eroe")
    hero.skill_percentages["ride"] = 90
    hero.quests = {"done": {"finimenti": {"count": 1}}}
    hero.gold = 1000
    srv.pcs = {1: NS(character=hero)}
    return NS(world=world, keeper=keeper, hero=hero, clock=clock)


def horse_mob(world: Any, name: str, keywords: str, **kw: Any) -> Any:
    """Un cavallo in stanza 1 con le parole chiave date."""
    m = make_mob(world, 1, name=name, race_id="horse", **kw)
    m.keywords = keywords
    return m


def ask(sw: Any, name: str, *args: str) -> list[str]:
    """Il comando di un giocatore ascoltato dallo stalliere; ritorna i messaggi nuovi."""
    before = len(sw.hero.said)
    assert spec.run("mob", sw.keeper, "command", who=sw.hero, name=name, args=list(args))
    return sw.hero.said[before:]


def say(ch: Any, *words: str) -> list[str]:
    """Esegue un comando del registro e ritorna i messaggi nuovi."""
    before = len(ch.said)
    COMMANDS[words[0]](ch, *words[1:])
    return ch.said[before:]


def test_requirements_and_purchase(sw: Any) -> None:
    hero = sw.hero
    assert ask(sw, "list")[0] == "mounts.stable.header"
    hero.skill_percentages["ride"] = 50
    assert ask(sw, "buy", "destriero") == ["mounts.stable.need_ride"]
    hero.skill_percentages["ride"] = 90
    hero.quests = {}
    assert ask(sw, "buy", "destriero") == ["mounts.stable.need_quest"]
    hero.quests = {"done": {"finimenti": {}}}
    assert ask(sw, "buy", "zzz") == ["mounts.stable.no_such"]
    assert ask(sw, "buy", "destriero") == ["mounts.stable.bought"] and hero.gold == 900
    assert ask(sw, "buy", "destriero") == ["mounts.stable.already"]
    assert personal.owned(hero)[0]["color"] == "marrone"


def test_at_most_eight_and_no_money(sw: Any) -> None:
    hero = sw.hero
    hero.personal_mounts = {"owned": [{"mob": 100 + i, "name": "", "color": "marrone", "dead": False} for i in range(8)], "active": None}
    assert ask(sw, "buy", "destriero") == ["mounts.stable.too_many"]
    hero.personal_mounts = {}
    hero.gold = 99
    assert ask(sw, "buy", "destriero") == ["mounts.stable.no_money"]


def test_call_dismiss_and_restore_after_thirty_minutes(sw: Any) -> None:
    hero = sw.hero
    ask(sw, "buy", "destriero")
    assert say(hero, "steed", "call", "destriero")[-1] == "commands.mounts.steed.call.arrived"
    horse = hero.active_mount
    assert horse.mount_owner == "Eroe" and horse.following is hero and horse.is_affected("CHARM")
    horse.hit_points_current = 10
    assert say(hero, "steed", "dismiss") == ["commands.mounts.steed.dismiss.done"] and hero.active_mount is None
    assert horse not in sw.world.rooms[1].characters_present
    say(hero, "steed", "call", "destriero")  # meno di 30 minuti: tornano i punti rimasti
    assert getattr(hero, "active_mount").hit_points_current == 10
    say(hero, "steed", "dismiss")
    sw.clock.t += 31 * 60
    say(hero, "steed", "call", "destriero")
    assert getattr(hero, "active_mount").hit_points_current == getattr(hero, "active_mount").hit_points_max


def test_call_only_at_the_boxes_and_list_states(sw: Any) -> None:
    hero = sw.hero
    assert say(hero, "steed", "list") == ["commands.mounts.steed.none"]
    ask(sw, "buy", "destriero")
    hero.room = sw.world.rooms[2]
    assert say(hero, "steed", "call", "destriero") == ["commands.mounts.steed.call.not_here"]
    assert len(say(hero, "steed", "list")) == 2 and say(hero, "steed", "x") == ["commands.mounts.steed.usage"]
    assert say(hero, "cavalcatura", "equipaggiamento") == ["commands.mounts.steed.unavailable"]


def test_name_color_stats_and_sacrifice(sw: Any) -> None:
    hero = sw.hero
    ask(sw, "buy", "destriero")
    say(hero, "steed", "call", "destriero")
    assert say(hero, "steed", "name", "Fulmine") == ["commands.mounts.steed.name.done"] and hero.gold == 895
    assert hero.active_mount.name == "Fulmine"
    assert len(say(hero, "steed", "color")) == 1 + len(personal.COLORS)  # intestazione e un colore per riga
    assert say(hero, "steed", "color", "2") == ["commands.mounts.steed.color.done"] and personal.owned(hero)[0]["color"] == "nero"
    assert hero.gold == 888 and len(say(hero, "steed", "stats")) == 1
    assert say(hero, "steed", "sacrifice", "fulmine") == ["commands.mounts.steed.sacrifice.done"]
    assert personal.owned(hero) == [] and hero.active_mount is None


def test_death_marks_it_dead_and_rebuying_costs_half(sw: Any) -> None:
    hero = sw.hero
    ask(sw, "buy", "destriero")
    say(hero, "steed", "call", "destriero")
    personal.on_death(hero.active_mount, sw.world.srv)
    assert personal.owned(hero)[0]["dead"] and hero.active_mount is None
    assert say(hero, "steed", "call", "destriero") == ["commands.mounts.steed.call.dead"]
    gold = hero.gold
    assert ask(sw, "buy", "destriero") == ["mounts.stable.rebought"] and hero.gold == gold - 50 and not personal.owned(hero)[0]["dead"]


def test_personal_mount_is_only_the_owners_and_cannot_be_attacked(sw: Any) -> None:
    hero = sw.hero
    ask(sw, "buy", "destriero")
    say(hero, "steed", "call", "destriero")
    horse = hero.active_mount
    other = make_player(sw.world, 1, name="Altro")
    assert say(other, "mount", "destriero") == ["commands.movement.mount.errors.not_yours"]
    assert say(other, "attack", "destriero") == ["commands.fight.attack.errors.personal_mount"]


def test_tie_blocks_everybody_else(sw: Any) -> None:
    horse = horse_mob(sw.world, "Ronzino", "ronzino")
    hero, other = sw.hero, make_player(sw.world, 1, name="Altro")
    assert say(hero, "lego", "nessuno") == ["commands.mounts.tie.not_here"]
    assert say(hero, "tie", "ronzino")[0] == "commands.mounts.tie.done" and horse.tied_by == "Eroe"
    assert say(other, "mount", "ronzino") == ["commands.movement.mount.errors.tied"]


def test_the_ridden_mount_obeys_follow_rider(sw: Any) -> None:
    hero = sw.hero
    ask(sw, "buy", "destriero")
    say(hero, "steed", "call", "destriero")
    horse = hero.active_mount
    horse.following = None
    hero.followers.clear()
    horse.ridden_by, hero.mounted_on = hero, horse
    COMMANDS["order"](hero, "Destriero", "follow", "rider")
    assert horse.following is hero


def test_stalliere_spec_is_implemented_and_needs_the_field() -> None:
    assert spec.status("mob", "stalliere") == "implemented" and spec.catalog("mob")["stalliere"].requires == ("stable",)
