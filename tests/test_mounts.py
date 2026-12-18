"""Cavalcature personali e stalle (manuale 9.4): acquisto, box, richiamo, nome, colore, sacrificio, morte, `lego` e ordini."""

from fakes import NS
from typing import Any

import pytest

from pachimud import spec
from pachimud.command.mounts import stable_sales
from pachimud.command.registry import COMMANDS
from pachimud.config.balance import balance
from pachimud.config.schema.pachimud import MountsConfig
from pachimud.fight.combat import attacks_per_round
from pachimud.mount import personal
from pachimud.objectives.service import DIRTY
from pachimud.mount.schema import StableProto

from test_mob_alive import mob as make_mob, player as make_player, world  # noqa: F401 - fixture: tre stanze in fila

STABLE = {"mounts": [{"mob": 61, "price": 100, "rent": 10}], "min_ride": 86, "quest": "finimenti", "name_cost": 5, "color_cost": 7,
          "gear": [{"id": "sella", "slot": "saddle", "name": {"it": "una sella"}, "price": 30, "hp": 20, "mv": 5, "armor": 10,
                    "ride": 20, "carry": 40}]}


@pytest.fixture
def sw(world: Any, monkeypatch: pytest.MonkeyPatch) -> Any:  # noqa: F811
    """Uno stalliere in stanza 1, un destriero (vnum 61) come prototipo e un eroe che sa cavalcare e ha fatto la quest."""
    srv = world.srv
    clock = NS(t=1_000_000.0)
    monkeypatch.setattr(personal, "now", lambda: clock.t)
    protos = {61: NS(short_description="un destriero", keywords="destriero cavallo", level=10)}
    srv.mob_manager = NS(mobs=srv.mobs, mobs_protos=protos,
                         get_new_instance=lambda v: horse_mob(world, "Destriero", "destriero cavallo", vnum=v))
    keeper = make_mob(world, 1, name="Filbir", spec="stalliere", stable=StableProto.model_validate(STABLE))
    protos[60] = NS(stable=keeper.stable)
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
    assert stable_sales(sw.hero, NS(name=name), list(args))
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
    assert personal.owned(hero)[0]["color"] == "brown"


def test_at_most_eight_and_no_money(sw: Any) -> None:
    hero = sw.hero
    hero.personal_mounts = {"owned": [{"mob": 100 + i, "name": "", "color": "brown", "dead": False} for i in range(8)], "active": None}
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
    assert say(hero, "cavalcatura", "equipaggiamento") == ["commands.mounts.steed.dismiss.none"]


def test_name_color_stats_and_sacrifice(sw: Any) -> None:
    hero = sw.hero
    ask(sw, "buy", "destriero")
    say(hero, "steed", "call", "destriero")
    assert say(hero, "steed", "name", "Fulmine") == ["commands.mounts.steed.name.done"] and hero.gold == 895
    assert hero.active_mount.name == "Fulmine"
    assert len(say(hero, "steed", "color")) == 1 + len(balance.mounts.colors)  # intestazione e un colore per riga
    assert say(hero, "steed", "color", "2") == ["commands.mounts.steed.color.done"] and personal.owned(hero)[0]["color"] == "black"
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
    assert spec.status("mob", "stalliere") == "alias" and spec.catalog("mob")["stalliere"].requires == ("stable",)


def bought_and_out(sw: Any) -> Any:
    """L'eroe compra il destriero e lo chiama."""
    ask(sw, "buy", "destriero")
    say(sw.hero, "steed", "call", "destriero")
    return sw.hero.active_mount


def test_harness_bonuses_last_and_are_lost_without_insurance(sw: Any) -> None:
    hero = sw.hero
    horse = bought_and_out(sw)
    carry = hero.max_carry_weight
    assert len(say(hero, "steed", "equipment")) == 4 and say(hero, "steed", "equipment", "zzz") == ["commands.mounts.steed.gear.no_such"]
    assert say(hero, "steed", "equipment", "sella") == ["commands.mounts.steed.gear.bought"] and hero.gold == 870
    assert horse.hit_points_max == 70 and horse.move_max >= 5 and horse.ride_bonus == 20
    hero.mounted_on = horse
    assert hero.max_carry_weight == carry + 40
    hero.mounted_on = None
    say(hero, "steed", "dismiss")
    say(hero, "steed", "call", "destriero")
    horse = getattr(hero, "active_mount")
    assert horse.hit_points_max == 70 and horse.hit_points_current == 50  # entro 30 minuti: i punti di prima
    personal.on_death(horse, sw.world.srv)
    assert personal.owned(hero)[0]["dead"] and "gear" not in personal.owned(hero)[0]


def test_insurance_at_the_bank_keeps_the_mount_and_its_harness_once(sw: Any) -> None:
    hero = sw.hero
    bought_and_out(sw)
    say(hero, "steed", "equipment", "sella")
    assert say(hero, "steed", "insurance") == ["commands.mounts.steed.insurance.not_bank"]
    hero.room.flags = ["BANK"]
    gold = hero.gold
    assert say(hero, "steed", "insurance") == ["commands.mounts.steed.insurance.done"] and hero.gold == gold - 20
    assert say(hero, "steed", "insurance") == ["commands.mounts.steed.insurance.already"]
    personal.on_death(hero.active_mount, sw.world.srv)
    record = personal.owned(hero)[0]
    assert not record["dead"] and "saddle" in record["gear"] and not record.get("insured") and hero.active_mount is None


def test_rental_is_paid_every_hour_until_the_money_ends(sw: Any) -> None:
    hero = sw.hero
    hero.gold = 25
    assert say(hero, "steed", "rent", "destriero")[-1] == "commands.mounts.steed.rent.done" and hero.gold == 15
    assert say(hero, "steed", "rent", "destriero") == ["commands.mounts.steed.rent.busy"]
    assert say(hero, "steed", "name", "Fulmine") == ["commands.mounts.steed.rent.not_yours"]
    personal.on_hour(sw.world.srv)
    assert hero.gold == 5 and hero.active_mount is not None
    personal.on_hour(sw.world.srv)
    assert hero.gold == 5 and hero.active_mount is None and personal.owned(hero) == []
    hero.gold = 100
    say(hero, "steed", "rent", "destriero")
    assert say(hero, "steed", "dismiss") == ["commands.mounts.steed.dismiss.done"] and hero.active_mount is None


def test_a_badly_wounded_fighting_mount_flees_to_the_stable(sw: Any) -> None:
    hero = sw.hero
    horse = bought_and_out(sw)
    horse.hit_points_current = 5
    personal.on_second(sw.world.srv)  # ferita ma non combatte: resta
    assert hero.active_mount is horse
    horse.fighting = make_mob(sw.world, 1)
    personal.on_second(sw.world.srv)
    assert hero.active_mount is None and personal.owned(hero)[0]["hp"] == 5 and not personal.owned(hero)[0]["dead"]


def test_food_lasts_for_a_while_and_survives_the_stable(sw: Any) -> None:
    hero = sw.hero
    horse = bought_and_out(sw)
    hay = NS(keywords="biada", short_description="la biada", affects={"HIT": 15, "HITROLL": 2}, weight=1, contents=[],
             proto=NS(object_type="MOUNT_FOOD", hours=8))
    hero.inventory.append(hay)
    assert say(hero, "steed", "feed", "biada") == ["commands.mounts.steed.feed.done"] and not hero.inventory
    assert horse.hit_points_max == 65 and horse.affects["MOUNT_FOOD"] == 8
    say(hero, "steed", "dismiss")
    say(hero, "steed", "call", "destriero")
    horse = getattr(hero, "active_mount")
    assert horse.hit_points_max == 65 and horse.affect_mods["MOUNT_FOOD"] == {"hit_points_max": 15, "hitroll": 2}


def test_names_wait_for_an_immortal_when_configured(sw: Any) -> None:
    hero = sw.hero
    sw.world.srv.cfg = NS(mounts=MountsConfig(name_approval=True), default_language="it")
    god = make_player(sw.world, 1, name="Dio", class_levels={"warrior": 60}, level=60)
    sw.world.srv.pcs[2] = NS(character=god)
    horse = bought_and_out(sw)
    assert say(hero, "steed", "name", "Fulmine") == ["commands.mounts.steed.name.pending"] and horse.name != "Fulmine"
    assert say(hero, "steed", "approve", "Eroe") == ["errors.level_required"]
    gold = hero.gold
    say(god, "steed", "reject", "Eroe")
    assert hero.gold == gold + 5 and personal.owned(hero)[0]["name"] == ""
    say(hero, "steed", "name", "Fulmine")
    say(god, "steed", "approve", "Eroe")
    assert personal.owned(hero)[0]["name"] == "Fulmine" and horse.name == "Fulmine"


def test_mounted_combat_and_saddle_give_back_attacks(sw: Any) -> None:
    hero = sw.hero
    horse = bought_and_out(sw)
    base = attacks_per_round(hero)
    hero.mounted_on = horse
    assert attacks_per_round(hero) == base / 2
    say(hero, "steed", "equipment", "sella")
    assert attacks_per_round(hero) == base / 2  # la sella da sola non insegna nulla
    hero.skill_percentages["mounted_combat"] = 50
    assert attacks_per_round(hero) == pytest.approx(base * 0.85)
    hero.skill_percentages["mounted_combat"] = 100
    assert attacks_per_round(hero) == base


def test_buying_counts_for_the_profile_objectives(sw: Any) -> None:
    account = NS(id=1, objectives=None)
    sw.hero.player.account = account
    ask(sw, "buy", "destriero")
    counters = account.objectives["counters"]
    assert counters["mounts_bought"] == 1 and counters["mount_kinds"] == 1
    DIRTY.clear()
