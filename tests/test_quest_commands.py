"""Comandi `quest`, `missione` e `leggende` e le regole delle missioni (manuale 9.5, 9.10)."""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud.command.registry import COMMANDS
from pachimud.quest import missions, state
from pachimud.quest.registry import QuestBook
from pachimud.quest.schema import LoaderQuestsFile

from test_mob_alive import mob as make_mob, player as make_player, world  # noqa: F401 - fixture: tre stanze in fila

GIVER = {"mob": 50, "time_limit_minutes": 60, "points_min": 5, "points_max": 5, "gold_min": 10, "gold_max": 10, "penalty_points": 3,
         "mob_targets": [60], "rewards": [{"id": "anello", "name": "Un anello", "object": 80, "price": 4}]}


class Clock:
    """L'ora reale finta delle missioni."""

    t = 1_000_000.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def mw(world: Any, monkeypatch: pytest.MonkeyPatch) -> Any:  # noqa: F811
    """Un assegnatario (Poldir, vnum 50) in stanza 1 con un bersaglio vivo (vnum 60) in stanza 3, un eroe di livello 10 e un orologio finto."""
    srv, clock = world.srv, Clock()
    for room in world.rooms.values():
        room.zone = NS(name="Ravnfjord")
    monkeypatch.setattr(missions, "now", clock)
    srv.quest_book = QuestBook()
    srv.quest_book.add(LoaderQuestsFile.model_validate({"mission_givers": [GIVER], "quests": [
        {"id": "a", "name": "Prima", "objectives": [{"id": "t", "type": "talk", "mob": 50}], "rewards": {"gold": 7}, "auto_complete": True}]}))
    poldir = make_mob(world, 1, name="Poldir", vnum=50)
    poldir.short_description = "Poldir"
    target = make_mob(world, 3, name="Sangue", vnum=60)
    srv.mob_manager = NS(mobs=srv.mobs, mobs_protos={60: NS(short_description="un sangue misto")})
    srv.zone_manager = NS(_objects_in_world=lambda: iter([NS(vnum=70)]))
    srv.object_manager = NS(objects_protos={70: NS(short_description="una gemma")},
                            get_new_instance=lambda v: NS(vnum=v, short_description=f"oggetto {v}"))
    hero = make_player(world, 1, name="Eroe")
    hero.set_class_level("warrior", 10)
    srv.pcs = {1: NS(character=hero)}
    return NS(world=world, hero=hero, poldir=poldir, target=target, clock=clock, srv=srv)


def act(ch: Any) -> dict[str, Any]:
    """La missione in corso (deve esserci)."""
    return missions.active(ch) or {}


def say(ch: Any, *words: str) -> list[str]:
    """Esegue un comando del registro e ritorna i messaggi nuovi."""
    before = len(ch.said)
    COMMANDS[words[0]](ch, *words[1:])
    return ch.said[before:]


def test_italian_names_and_prefixes_are_registered() -> None:
    assert COMMANDS["missione"] is COMMANDS["mission"] and COMMANDS["leggende"] is COMMANDS["legends"] and "quest" in COMMANDS


def test_ask_needs_level_giver_and_is_one_at_a_time(mw: Any) -> None:
    hero = mw.hero
    hero.set_class_level("warrior", 5)
    assert say(hero, "missione", "chiedo") == ["commands.quest.mission.refused.level"]
    hero.set_class_level("warrior", 6)
    hero.room = mw.world.rooms[2]
    assert say(hero, "missione", "chiedo") == ["commands.quest.mission.no_giver"]
    hero.room = mw.world.rooms[1]
    out = say(hero, "missione", "chiedo")
    assert out == ["commands.quest.mission.asked", "commands.quest.mission.info.mob", "commands.quest.mission.info.zone"]
    assert act(hero)["target"] == 60 and act(hero)["deadline"] == 1_000_000 + 3600
    assert say(hero, "missione", "chiedo") == ["commands.quest.mission.refused.active"]
    assert say(hero, "missione", "i")[0] == "commands.quest.mission.info.mob"  # `info` e' l'unico sotto-comando che comincia per i
    assert say(hero, "missione", "c") == ["commands.quest.mission.usage"]  # chiedo, completa, compro


def test_kill_complete_rewards_cooldown_and_statistics(mw: Any) -> None:
    hero = mw.hero
    say(hero, "missione", "chiedo")
    assert say(hero, "missione", "completa") == ["commands.quest.mission.not_done"]
    hero.grouped = False
    missions.on_kill(hero, mw.target)
    assert act(hero)["killed"]
    gold = hero.gold
    mw.clock.t += 600
    assert say(hero, "missione", "completa") == ["commands.quest.mission.reward"]
    assert (missions.points(hero), hero.gold) == (5, gold + 10) and hero.missions["done"] == 1 and hero.missions["done_mob"] == 1 and not act(hero)
    assert say(hero, "missione", "chiedo") == ["commands.quest.mission.refused.cooldown"]  # 30 minuti reali dopo una missione riuscita
    assert say(hero, "missione", "tempo") == ["commands.quest.mission.time_wait"]
    mw.clock.t += 30 * 60
    assert say(hero, "missione", "chiedo")[0] == "commands.quest.mission.asked"


def test_group_kill_counts_and_splits_points_and_gold(mw: Any) -> None:
    hero = mw.hero
    friend = make_player(mw.world, 1, name="Amico")
    mw.srv.pcs[2] = NS(character=friend)
    hero.grouped, friend.grouped, friend.following = True, True, hero
    hero.followers.append(friend)
    say(hero, "missione", "chiedo")
    missions.on_kill(friend, mw.target)  # il colpo di grazia e' del compagno
    assert act(hero)["killed"] and act(hero)["group"] == 2 and act(hero)["helpers"] == ["Amico"]
    gold = (hero.gold, friend.gold)
    say(hero, "missione", "completa")
    assert (missions.points(hero), missions.points(friend)) == (2, 2) and (hero.gold, friend.gold) == (gold[0] + 5, gold[1] + 5)
    assert hero.missions["done"] == 1 and friend.missions.get("done", 0) == 0  # le statistiche restano a chi aveva la missione


def test_object_mission_completes_by_carrying_it_without_handing_it_over(mw: Any) -> None:
    hero = mw.hero
    mw.srv.quest_book.givers[50].object_targets.append(70)
    mw.srv.quest_book.givers[50].mob_targets.clear()
    say(hero, "missione", "chiedo")
    assert act(hero)["kind"] == "object" and "una gemma" not in missions.describe(hero, act(hero))[0]
    assert say(hero, "missione", "completa") == ["commands.quest.mission.not_done"]
    gem = NS(vnum=70)
    hero.inventory.append(gem)
    say(hero, "missione", "completa")
    assert hero.missions["done_object"] == 1 and gem in hero.inventory


def test_expiry_costs_points_and_refusing_costs_double_and_skips_the_pause(mw: Any) -> None:
    hero = mw.hero
    hero.missions.update(points=10)
    say(hero, "missione", "chiedo")
    mw.clock.t += 30 * 60
    assert say(hero, "missione", "tempo") == ["commands.quest.mission.time_spent", "commands.quest.mission.time_left"]
    mw.clock.t += 31 * 60  # oltre i 60 minuti
    assert say(hero, "missione", "info") == ["commands.quest.mission.expired", "commands.quest.mission.none"]
    assert (missions.points(hero), hero.missions["failed"]) == (7, 1)
    say(hero, "missione", "chiedo")
    assert say(hero, "missione", "rifiuto") == ["commands.quest.mission.refused_by_you"]
    assert (missions.points(hero), hero.missions["refused"]) == (1, 1)  # il doppio della penalita': 7 - 6
    assert say(hero, "missione", "chiedo")[0] == "commands.quest.mission.asked"  # subito, senza aspettare


def test_expire_ticks_for_players_only_and_never_goes_below_zero(mw: Any) -> None:
    hero = mw.hero
    assert not missions.expire(NS())  # type: ignore[arg-type]
    say(hero, "missione", "chiedo")
    mw.clock.t += 7200
    assert missions.expire(hero) and missions.points(hero) == 0


def test_list_and_buy_with_mission_points(mw: Any) -> None:
    hero = mw.hero
    out = say(hero, "missione", "lista")
    assert out[0] == "commands.quest.mission.list_header" and out[1] == "commands.quest.mission.list_line" and out[-1] == "commands.quest.mission.list_footer"
    assert say(hero, "missione", "compro", "anello") == ["commands.quest.mission.buy_points"]
    assert say(hero, "missione", "compro", "boh") == ["commands.quest.mission.buy_unknown"]
    hero.missions["points"] = 25_000
    say(hero, "missione", "compro", "anello")
    assert missions.points(hero) == 24_996 and [o.vnum for o in hero.inventory] == [80]
    missions._grant(hero, 100, 0)
    assert missions.points(hero) == missions.MAX_POINTS  # tetto di 20.000


def test_quest_commands_list_and_info(mw: Any) -> None:
    hero = mw.hero
    assert say(hero, "quest", "info") == ["commands.quest.quest.no_active"]
    assert say(hero, "quest") == ["commands.quest.quest.done_header", "commands.quest.quest.none"]
    state.start(hero, mw.srv.quest_book.quests["a"])
    hero.said.clear()
    assert say(hero, "quest", "lista")[-2:] == ["commands.quest.quest.active_header", "commands.quest.quest.active_line"]
    assert say(hero, "quest", "info", "pri") == ["commands.quest.quest.title", "commands.quest.quest.objective"]
    state.advance(hero, mw.srv.quest_book.quests["a"], "t")  # auto_complete: completata subito
    assert say(hero, "quest", "lista")[:2] == ["commands.quest.quest.done_header", "commands.quest.quest.done_line"]
    assert say(hero, "quest", "dico", "ciao") == ["commands.quest.quest.divine"]
    assert say(hero, "quest", "boh") == ["commands.quest.quest.usage"]


def test_legends_lists_current_and_lapsed_including_offline_characters(mw: Any) -> None:
    hero = mw.hero
    mw.srv.quest_book.add(LoaderQuestsFile.model_validate({"quests": [{"id": "b", "name": "B", "objectives": [{"id": "t", "type": "talk", "mob": 50}]}]}))
    hero.quests["done"] = {"a": {"count": 1}, "b": {"count": 1}}

    class Session:
        async def execute(self, query: Any) -> Any:
            return NS(all=lambda: [("Antico", {"done": {"a": {}}, "legend": True}), ("Altro", {"done": {"a": {}}}), ("Eroe", {})])

    @contextlib.asynccontextmanager
    async def get_session() -> AsyncIterator[Any]:
        yield Session()

    mw.srv.get_session = get_session
    hero.said.clear()
    asyncio.run(COMMANDS["leggende"](hero))
    assert hero.said == ["commands.quest.legends.current", "Eroe", "commands.quest.legends.decayed", "Antico"]
