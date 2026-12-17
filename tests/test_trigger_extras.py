"""Trigger: variabili persistenti dei giocatori, `mpcall` e programmi di zona, `mpdelay`, `mplog`, `mpmovecorpse`, `mpobtadvance`, `mpbreath`,
`mphelpclan` e le condizioni di conteggio, stato e mondo (`docs/trigger.md`)."""

import logging
from pathlib import Path
from fakes import NS
from typing import Any

import pytest

from pachimud.config.schema.pachimud import TriggersConfig
from pachimud.content import triggercheck, validate
from pachimud.object.enums import ObjectWearPosition
from pachimud.trigger import engine, mpcommands
from pachimud.trigger.schema import Condition, IfBlock, Program, ProgramsFile, Trigger

from test_mob_alive import mob as make_mob, player as make_player, world  # noqa: F401 - fixture: tre stanze in fila
from test_trigger_world import mp  # noqa: F401 - fixture: mob, giocatore e server minimo per i comandi MP


def _ctx(mp: Any, **kw: Any) -> Any:
    return engine.Ctx(kw.pop("owner", mp.boss), kw.pop("actor", mp.hero), "", kw.pop("item", None), mp.world.rooms[1], mp.world.srv, **kw)


@pytest.fixture(autouse=True)
def _clean() -> Any:
    engine._delayed.clear()
    yield
    engine._delayed.clear()


# --- variabili persistenti ---


def test_player_vars_set_add_unset_and_pvar(mp: Any) -> None:
    mp.run("mpsetvar $n fase due parole", "mpsetvar $n conta 3", "mpaddvar $n conta 4")
    assert mp.hero.trigger_vars == {"fase": "due parole", "conta": "7"}
    assert engine.check(Condition(pvar={"conta": ">= 7", "fase": "/ due"}), _ctx(mp))
    assert not engine.check(Condition(pvar={"conta": "> 7"}), _ctx(mp))
    assert not engine.check(Condition(pvar={"conta": "7"}, who="i"), _ctx(mp))  # un mob non ha variabili persistenti
    mp.run("mpunsetvar $n conta")
    assert mp.hero.trigger_vars == {"fase": "due parole"}
    assert engine.check(Condition(pvar={"conta": ""}), _ctx(mp))  # assente = vuota


def test_player_vars_skip_mobs_and_survive_save_columns() -> None:
    from pachimud.character.character import Character
    from pachimud.character.models import PlayerCharacter

    assert "trigger_vars" in PlayerCharacter.__table__.columns
    assert Character.__dataclass_fields__["trigger_vars"].default_factory() == {}


def test_pvar_all_selects_everyone_but_the_owner(mp: Any) -> None:
    other = make_player(mp.world, 1, name="Altro")
    mp.run("mpsetvar all visto 1")
    assert mp.hero.trigger_vars == other.trigger_vars == {"visto": "1"} and mp.boss.trigger_vars == {}


# --- mpcall e programmi ---


def test_mpcall_runs_trigger_by_id_and_zone_program(mp: Any) -> None:
    mp.boss.triggers[:] = [Trigger(type="speech", actions=["mpcall saluta", "mpcall comune"]),
                           Trigger(type="random", id="saluta", actions=["mpecho Ciao"])]
    mp.world.srv.trigger_programs = {"comune": Program(id="comune", actions=["mpecho Programma"])}
    mp.world.srv.zone_manager.zones = {"z": NS()}
    engine.fire(mp.boss, "speech", mp.hero, "x")
    assert mp.hero.said == ["Ciao", "Programma"]


def test_mpcall_depth_limit_and_missing_id(mp: Any, caplog: pytest.LogCaptureFixture) -> None:
    mp.boss.triggers[:] = [Trigger(type="speech", actions=["mpcall giro"]), Trigger(type="random", id="giro", actions=["mpecho x", "mpcall giro"])]
    mp.world.srv.cfg = NS(triggers=TriggersConfig(max_call_depth=3, max_actions_per_pulse=100))
    mp.world.srv.trigger_programs = {}
    mp.world.srv.zone_manager.zones = {"z": NS()}
    with caplog.at_level(logging.WARNING):
        engine.fire(mp.boss, "speech", mp.hero, "x")
        mp.run("mpcall nonesiste")
    assert mp.hero.said == ["x", "x", "x"]
    assert "troppi richiami" in caplog.text and "nessun trigger o programma" in caplog.text


def test_program_schema_and_loader(tmp_path: Path) -> None:
    from pachimud.trigger.programs import load_programs

    (tmp_path / "programs_uno.yaml").write_text("programs:\n  - id: a\n    actions: [say ciao]\n  - id: b\n    actions:\n      - if: {chance: 100}\n        then: [say si]\n")
    (tmp_path / "programs_rotto.yaml").write_text("programs: [{id: 'due parole', actions: [say x]}]\n")
    assert set(load_programs([tmp_path])) == {"a", "b"}  # il file errato e' saltato
    with pytest.raises(ValueError):
        ProgramsFile.model_validate({"programs": [{"id": "x", "actions": []}]})


# --- mpdelay ---


def test_mpdelay_runs_after_the_wait_with_variables_expanded_then(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    now = [100.0]
    monkeypatch.setattr(engine.time, "monotonic", lambda: now[0])
    mp.world.srv.mob_manager.mobs = {mp.boss.instance_id: mp.boss}
    mp.run("mpdelay 5 mpechoat $n Ciao $n")
    assert mp.hero.said == [] and len(engine._delayed) == 1
    now[0] = 104.0
    engine.run_delayed(mp.world.srv)
    assert mp.hero.said == []
    now[0] = 105.0
    engine.run_delayed(mp.world.srv)
    assert mp.hero.said == ["Ciao Eroe"]
    assert engine._delayed == []


def test_mpdelay_limits_and_dead_owner(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    mp.world.srv.cfg = NS(triggers=TriggersConfig(max_delayed=2, max_delay_seconds=10))
    mp.world.srv.mob_manager.mobs = {mp.boss.instance_id: mp.boss}
    mp.run("mpdelay 5 mpecho uno", "mpdelay 5 mpecho due", "mpdelay 5 mpecho tre")
    assert len(engine._delayed) == 2  # il terzo e' scartato
    assert max(due for due, _, _ in engine._delayed) <= engine.time.monotonic() + 10 + 1
    mp.boss.is_dead = True
    monkeypatch.setattr(engine.time, "monotonic", lambda: 10**9)
    engine.run_delayed(mp.world.srv)
    assert mp.hero.said == [] and engine._delayed == []  # il mob e' morto: niente


def test_mpdelay_syntax() -> None:
    assert mpcommands.parse("mpdelay", ["5", "say", "ciao"])[0] is None
    for bad in ([], ["5"], ["0", "say"], ["x", "say"], ["5", "mpdelay", "3", "say"]):
        assert mpcommands.parse("mpdelay", bad)[0] is not None, bad


# --- mplog, mpmovecorpse, mpobtadvance ---


def test_mplog_writes_the_log(mp: Any, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        mp.run("mplog il giocatore $n e' passato")
    assert "il giocatore Eroe e' passato" in caplog.text


def test_mpmovecorpse_moves_a_player_corpse(mp: Any) -> None:
    from pachimud.object.object import make_corpse_object

    corpse = make_corpse_object("Eroe", "", 10)
    corpse.state["pc"] = True
    mob_corpse = make_corpse_object("Orco", "", 5)
    mp.world.rooms[2].objects_present[:] = [corpse, mob_corpse]
    mp.run("mpmovecorpse Eroe 3")
    assert corpse in mp.world.rooms[3].objects_present and corpse not in mp.world.rooms[2].objects_present
    assert mob_corpse in mp.world.rooms[2].objects_present  # quello di un mob non si tocca
    mp.run("mpmovecorpse Eroe 999")  # stanza che non esiste: si logga e basta
    assert corpse in mp.world.rooms[3].objects_present


def test_mpobtadvance_advances_a_counter(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, int]] = []
    monkeypatch.setattr("pachimud.objectives.service.add", lambda ch, counter, amount=1, **kw: seen.append((ch.name + counter, amount)))
    mp.run("mpobtadvance $n war_points", "mpobtadvance $n war_points 5", "mpobtadvance Capo war_points")
    assert seen == [("Eroewar_points", 1), ("Eroewar_points", 5)]  # mai su un mob
    for bad in (["$n"], ["$n", "x", "0"], ["$n", "x", "5000"], ["$n", "due parole"]):
        assert mpcommands.parse("mpobtadvance", bad)[0] is not None, bad


# --- mpbreath e mphelpclan ---


def test_mpbreath_uses_the_breath_weapons(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.fight import breath

    hit: list[str] = []
    breath.breath_weapon("prova")(lambda ch, victim, level: hit.append(victim.name))
    monkeypatch.setattr(breath, "breathe", lambda ch, target, cost, func: func(ch, target, 5) if func else None)
    try:
        mp.run("mpbreath prova")
        assert hit == ["Eroe"]
        mp.run("mpbreath inesistente")  # si logga e basta
        assert hit == ["Eroe"]
    finally:
        breath.unregister_breath_weapon("prova")
    assert mpcommands.parse("mpbreath", [])[0] is not None and mpcommands.parse("mpbreath", ["fire", "$n"])[0] is None


def test_mphelpclan_calls_the_same_clan_in_the_zone(mp: Any) -> None:
    w = mp.world
    for r in w.rooms.values():
        r.zone_id = 1
    mp.boss.clan_id, mp.boss.fighting = "2011", mp.hero
    friend, stranger = (make_mob(w, 2, name=n) for n in ("Amico", "Estraneo"))
    far = make_mob(w, 3, name="Lontano")
    friend.clan_id, stranger.clan_id, far.clan_id = "2011", "9", "2011"
    far.room.zone_id = 2
    w.srv.mob_manager.mobs = {i: m for i, m in enumerate(w.srv.mobs.values())}
    mp.run("mphelpclan")
    assert friend.room is w.rooms[1] and stranger.room is w.rooms[2] and far.room is w.rooms[3]
    assert ("Amico", "attack", "eroe") in mp.cmds


# --- condizioni di conteggio, stato e mondo ---


def _item(vnum: int, kind: str = "ARMOR", **proto: Any) -> Any:
    return NS(vnum=vnum, short_description=f"o{vnum}", contents=[], keywords="o", proto=NS(object_type=kind, scripts=[], **proto), state={})


def test_counts_by_type_and_complete(mp: Any) -> None:
    w, hero = mp.world, mp.hero
    inner = _item(7)
    bag = _item(8, "CONTAINER")
    bag.contents = [inner]
    w.rooms[1].objects_present[:] = [bag, _item(9, "WEAPON")]
    hero.inventory[:] = [_item(5, "WEAPON"), _item(6, "WEAPON")]
    hero.equipped[ObjectWearPosition.HEAD] = _item(4)
    ctx = _ctx(mp)
    assert engine.check(Condition(otyperoom={"WEAPON": "== 1", "arma": "1", "CONTAINER": ">= 1"}), ctx)
    assert engine.check(Condition(otypeinv={"arma": "== 2"}, otypewear={"armatura": "1"}, otypecarry={"ARMOR": "1", "WEAPON": "2"}), ctx)
    assert engine.check(Condition(ovnumherecomplete={"7": "== 1"}), ctx)
    assert not engine.check(Condition(ovnumhere={"7": "== 1"}), ctx)  # dentro il contenitore: solo la variante `complete`
    assert engine.check(Condition(hasslotfilled="head"), ctx) and not engine.check(Condition(hasslotfilled="WIELD"), ctx)


def test_players_without_immortals_and_group_here(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    w, hero = mp.world, mp.hero
    god = make_player(w, 1, name="Dio")
    monkeypatch.setattr("pachimud.character.saving.is_immortal", lambda c: c is god)
    ctx = _ctx(mp)
    assert engine.check(Condition(pcinroom=2, pcinroomnoimmo=1, pcinzonenoimmo=">= 1"), ctx)
    friend = make_player(w, 2, name="Amica")
    hero.grouped = friend.grouped = True
    friend.following = hero
    hero.followers = [friend]
    assert engine.check(Condition(isgroupnumber=2, isgroupnumberhere=1), ctx)
    friend.room = w.rooms[1]
    assert engine.check(Condition(isgroupnumberhere=2), ctx)


def test_state_world_conditions(mp: Any) -> None:
    w, hero = mp.world, mp.hero
    ctx = _ctx(mp)
    w.rooms[1].zone = NS(zone_id="RavnFjord", rooms={})
    assert engine.check(Condition(zone="RavnFjord"), ctx) and engine.check(Condition(zone="/ ravn"), ctx) and not engine.check(Condition(zone="Altra"), ctx)
    hero.last_cmd = "scava"
    assert engine.check(Condition(lastcmd="scava"), ctx) and not engine.check(Condition(lastcmd="/ chiudi"), ctx)
    assert engine.check(Condition(ismobinvis=False), ctx)
    hero.quests = {"active": {"a": {}, "b": {}}, "done": {}}
    assert engine.check(Condition(nquest=2, hasquest="a"), ctx) and not engine.check(Condition(hasquest="z"), ctx)
    assert not engine.check(Condition(nquest=1), ctx)


def test_opened_and_objval(mp: Any) -> None:
    from pachimud.zone.room.enums import Direction

    w = mp.world
    room = w.rooms[1]
    ctx = _ctx(mp, item=_item(3, "WEAPON", dice_count=3, die_size=4))
    exits = dict(room.exits)
    try:
        room.exits[Direction.NORTH] = NS(door_flag=NS(name="NONE"), is_open=False)
        room.exits[Direction.EAST] = NS(door_flag=NS(name="DOOR"), is_open=False)
        assert engine.check(Condition(opened={"nord": True, "east": False, "west": False}), ctx)
        room.exits[Direction.EAST].is_open = True
        assert engine.check(Condition(opened={"e": True}), ctx)
    finally:
        room.exits.clear()
        room.exits.update(exits)
    assert engine.check(Condition(objval={"dice_count": ">= 3", "die_size": "4"}), ctx)
    assert not engine.check(Condition(objval={"dice_count": "> 3"}), ctx) and not engine.check(Condition(objval={"no_such_field": "1"}), ctx)


# --- validate ---


def _codes(*actions: Any, forms: dict[str, Any] | None = None, kind: str = "mob") -> list[str]:
    report = validate.Report()
    triggercheck.check_actions(report, "x", kind, list(actions), Path("f.yaml"), lambda *k: 1, ("triggers", 0, "actions"), {}, {}, forms or {})
    return [i.code for i in report.issues]


def test_validate_new_actions_and_conditions() -> None:
    forms = {"call": {"saluta": None}}
    assert _codes("mpcall saluta", "mpsetvar $n fase 2", "mpaddvar $n fase 1", "mpunsetvar $n fase", "mpdelay 5 say ciao", "mplog ciao",
                  "mpmovecorpse $n 3", "mpobtadvance $n war_points 2", "mpbreath fire $n", "mphelpclan", forms=forms) == []
    assert _codes("mpcall altro", forms=forms) == ["trigger-call-missing"]
    assert _codes("mpbreath nonesiste") == ["breath-unknown"]
    assert _codes("mpdelay 5 inesistente") == ["trigger-command-unknown"]
    assert _codes("mpsetvar $n", "mpdelay x say ciao") == ["trigger-command-invalid", "trigger-command-invalid"]
    assert _codes("mpbreath fire", kind="object") == ["trigger-command-unknown"]  # solo i mob soffiano
    ok = IfBlock.model_validate({"if": {"pvar": {"fase": ">= 2"}, "hasslotfilled": "HEAD", "opened": {"nord": True}, "objval": {"armor_class": "> 1"},
                                        "otyperoom": {"arma": "> 0"}, "pcinroomnoimmo": 1, "lastcmd": "/ x", "zone": "x", "nquest": 1}, "then": ["say ok"]})
    assert _codes(ok) == []
    bad = IfBlock.model_validate({"if": {"hasslotfilled": "NASO", "opened": {"su-e-giu": True}, "objval": {"a": "boh"}, "otypeinv": {"x": 1}, "pcinroomnoimmo": "boh"},
                                  "then": ["say ok"]})
    assert _codes(bad) == ["trigger-condition-invalid"] * 5


def test_validate_duplicate_trigger_ids_and_programs() -> None:
    owner = NS(triggers=[Trigger(type="random", id="a", actions=["say x"]), Trigger(type="random", id="a", actions=["say y"]),
                         Trigger(type="speech", actions=["mpcall a", "mpcall b"])])
    report = validate.Report()
    triggercheck.check_triggers(report, "mob 1", "mob", owner, Path("f.yaml"), lambda *k: 1, {}, {}, "triggers", {"program": {"b": None}})
    assert [i.code for i in report.issues] == ["trigger-id-duplicate"] * 2  # uno per ogni trigger con l'id ripetuto
    files = [(ProgramsFile.model_validate({"programs": [{"id": "p", "actions": ["mpcall p", "mpcall q"]}, {"id": "p", "actions": ["say x"]}]}), Path("p.yaml"))]
    report = validate.Report()
    assert set(triggercheck.check_programs(report, files, {}, {}, {})) == {"p"}
    assert sorted(i.code for i in report.issues) == ["trigger-call-missing", "trigger-id-duplicate"]


GUARD = [{"if": {"who": "any", "iskiller": True}, "then": ["mpkill $n"], "else": ["mpecho calma"]}]


def test_random_guard_attacks_only_a_visible_killer(mp: Any) -> None:
    """La `guardia_cittadina` scritta in YAML: in un `random` non c'e' `$n`, lo sceglie `who: any`."""
    mp.boss.triggers = [Trigger.model_validate({"type": "random", "actions": GUARD})]
    for killer, hidden, attacks in ((False, False, False), (True, False, True), (True, True, False)):
        mp.cmds.clear()
        mp.hero.said.clear()
        mp.hero.is_player_killer, mp.hero.hidden = killer, hidden
        engine.new_pulse()
        engine.fire(mp.boss, "random")
        assert mp.cmds == ([("Capo", "attack", "Eroe")] if attacks else [])
        assert mp.hero.said == ([] if attacks else ["calma"])
