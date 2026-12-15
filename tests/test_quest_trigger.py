"""Integrazione delle quest col motore dei trigger: azione `mpquest`, condizione `quest:` e controlli di `pachimud validate`."""

from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

from pachimud.content import triggercheck, validate
from pachimud.quest import state
from pachimud.quest.registry import QuestBook
from pachimud.quest.schema import LoaderQuestsFile
from pachimud.trigger import mpcommands
from pachimud.trigger.schema import IfBlock

from test_mob_alive import mob as make_mob, player as make_player, world  # noqa: F401 - fixture: tre stanze in fila
from test_trigger_world import mp  # noqa: F401 - fixture: mob, giocatore e server minimo per i comandi MP

QUESTS = {
    "quests": [
        {"id": "q", "name": "Q", "objectives": [{"id": "k", "type": "kill", "mob": 7}, {"id": "t", "type": "talk", "mob": 1}], "rewards": {"gold": 5}},
    ]
}


def _book() -> QuestBook:
    book = QuestBook()
    book.add(LoaderQuestsFile.model_validate(QUESTS))
    return book


def test_mpquest_syntax() -> None:
    for args in (["give", "$n", "q"], ["complete", "$n", "q"], ["fail", "$n", "q"], ["advance", "$n", "q", "t"]):
        assert mpcommands.parse("mpquest", args) == (None, [("quest", "q")])
    for args in ([], ["give", "$n"], ["advance", "$n", "q"], ["give", "$n", "q", "x"], ["dai", "$n", "q"], ["give", "$n", "due parole"]):
        assert mpcommands.parse("mpquest", args)[0] is not None, args


def test_mob_gives_advances_and_completes_a_quest(mp: Any) -> None:
    mp.world.srv.quest_book = _book()
    hero = mp.hero
    mp.run(IfBlock.model_validate({"if": {"quest": {"q": "none"}}, "then": ["mpquest give $n q", "mpquest advance $n q t"]}))
    assert state.state_of(hero, "q") == state.ACTIVE  # `talk` fatto, `kill` no
    mp.run(IfBlock.model_validate({"if": {"quest": {"q": "ready"}}, "then": ["mpquest complete $n q"], "else": ["say Torna con il topo."]}))
    assert state.state_of(hero, "q") == state.ACTIVE
    state.on_kill(hero, NS(vnum=7))
    assert state.state_of(hero, "q") == state.READY
    mp.run(IfBlock.model_validate({"if": {"quest": {"q": "ready"}}, "then": ["mpquest complete $n q"]}))
    assert state.state_of(hero, "q") == state.DONE and hero.gold == 5
    mp.run("mpquest give Capo q", "mpquest give $n nonesiste")  # un mob non ha quest; una quest ignota si logga e basta
    assert state.state_of(hero, "q") == state.DONE


def test_quest_condition_does_not_apply_to_mobs(mp: Any) -> None:
    from pachimud.trigger import engine
    from pachimud.trigger.schema import Condition

    mp.world.srv.quest_book = _book()
    ctx = engine.Ctx(mp.boss, mp.hero, "", None, mp.world.rooms[1], mp.world.srv)
    assert engine.check(Condition(quest={"q": "none"}), ctx)
    assert not engine.check(Condition(quest={"q": "none"}, who="i"), ctx)  # il mob stesso non ha quest


def test_validate_checks_quest_ids_states_and_objectives() -> None:
    def codes(*actions: Any) -> list[str]:
        report = validate.Report()
        quests = {q["id"]: LoaderQuestsFile.model_validate(QUESTS).quests[0] for q in QUESTS["quests"]}
        triggercheck.check_actions(report, "x", "mob", list(actions), Path("f.yaml"), lambda *k: 1, ("triggers", 0, "actions"), {}, {},  # type: ignore[arg-type]
                                {"quest": quests})
        return [i.code for i in report.issues]

    assert codes("mpquest give $n q", "mpquest advance $n q t", "mpquest complete $n q", IfBlock.model_validate({"if": {"quest": {"q": "ready"}}, "then": ["say ok"]})) == []
    assert codes("mpquest give $n zzz") == ["trigger-quest-missing"]
    assert codes("mpquest advance $n q zzz") == ["trigger-command-invalid"]
    assert codes("mpquest give $n") == ["trigger-command-invalid"]
    assert codes(IfBlock.model_validate({"if": {"quest": {"zzz": "boh"}}, "then": ["say ok"]})) == ["trigger-quest-missing", "trigger-condition-invalid"]


def test_ravnfjord_example_quest_full_flow(mp: Any) -> None:
    """La quest di esempio di RavnFjord (`definitions/zones/RavnFjord/quests.yaml`) con il trigger vero della guardia."""
    from pachimud.config import load_yaml
    from pachimud.mob.schema.loader_mob import LoaderMobsFile
    from pachimud.quest.registry import load_book
    from pachimud.trigger import engine

    zone = Path(__file__).parent.parent / "definitions" / "zones" / "RavnFjord"
    mp.world.srv.quest_book = load_book([zone])
    guard = next(m for m in load_yaml(zone / "mobs.yaml", LoaderMobsFile).mobs if m.vnum == 400000)
    mp.boss.triggers = list(guard.triggers)
    hero = mp.hero

    def talk() -> None:
        engine.new_pulse()
        engine.fire(mp.boss, "speech", hero, "ho bisogno di aiuto")

    talk()
    assert state.state_of(hero, "ravn_topi") == state.ACTIVE
    state.on_enter(hero, NS(vnum=400002))
    state.on_kill(hero, NS(vnum=400002))
    talk()  # i topi non sono finiti: la guardia non paga
    assert state.state_of(hero, "ravn_topi") == state.ACTIVE
    state.on_kill(hero, NS(vnum=400002))
    assert state.state_of(hero, "ravn_topi") == state.READY
    gold = hero.gold
    talk()
    assert state.state_of(hero, "ravn_topi") == state.DONE and hero.gold == gold + 50 and hero.quests["done"]["ravn_topi"]["count"] == 1
