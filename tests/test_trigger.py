"""Trigger dei mob (`docs/trigger.md`): speech, greet, give, random, death, limiti anti-loop e interruttore."""

from types import SimpleNamespace as NS
from typing import Any

import pytest
from pydantic import ValidationError

from pachimud.config.schema.pachimud import TriggersConfig
from pachimud.trigger import Trigger, engine
from pachimud.trigger.schema import Condition, IfBlock


class FakeMob:
    """Un mob minimo: registra i comandi che esegue."""

    def __init__(self, *triggers: Trigger, cfg: TriggersConfig | None = None) -> None:
        self.name, self.triggers, self.is_mob = "Gino", list(triggers), True
        self.srv = NS(cfg=NS(triggers=cfg)) if cfg else None


@pytest.fixture
def done(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    """I comandi eseguiti dai trigger, senza eseguirli davvero."""
    calls: list[tuple[str, ...]] = []
    monkeypatch.setattr("pachimud.command.registry.execute_command", lambda mob, name, *a: calls.append((name, *a)))
    engine.new_pulse()
    return calls


def trig(**kw: Any) -> Trigger:
    return Trigger(**{"type": "speech", "actions": ["say Ciao $n"], **kw})


def test_unknown_type_and_empty_actions_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Trigger(type="boh", actions=["say x"])  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        Trigger(type="greet", actions=[])


def test_speech_matches_keywords_or_phrase() -> None:
    assert engine.matches(trig(argument="aiuto bisogno"), "mi serve aiuto!")
    assert not engine.matches(trig(argument="aiuto"), "aiutami")
    assert engine.matches(trig(argument="p ti offro"), "Io ti offro il mio aiuto")
    assert engine.matches(trig(), "qualsiasi cosa")


def test_fire_expands_variables(done: list[tuple[str, ...]]) -> None:
    mob = FakeMob(trig(actions=["say Ciao $n, dici $t $$"]))
    assert engine.fire(mob, "speech", NS(name="Luca"), "aiuto")  # type: ignore[arg-type]
    assert done == [("say", "Ciao", "Luca,", "dici", "aiuto", "$")]


def test_mp_event_per_il_client_italiano(done: list[tuple[str, ...]]) -> None:
    sent: list[tuple[str, Any]] = []
    speaker = NS(name="Luca", player=NS(gmcp_italian=True, send_gmcp=lambda package, data=None, force=False: sent.append((package, data))))
    mob = FakeMob(trig())
    mob.is_mob, mob.vnum, mob.short_description = True, 4001, "il vecchio bardo"  # type: ignore[attr-defined]
    assert engine.fire(mob, "speech", speaker, "ciao")  # type: ignore[arg-type]
    assert sent == [("MP.Event", {"evento": 2, "elemento": "mob", "vnum": 4001, "descr": "il vecchio bardo"})]
    speaker.player.gmcp_italian = False
    sent.clear()
    engine.fire(mob, "speech", speaker, "ciao")  # type: ignore[arg-type]
    assert sent == []


def test_other_types_do_not_fire(done: list[tuple[str, ...]]) -> None:
    assert not engine.fire(FakeMob(trig()), "greet")  # type: ignore[arg-type]
    assert done == []


def test_actions_per_pulse_limit(done: list[tuple[str, ...]]) -> None:
    mob = FakeMob(trig(actions=["say a"] * 5), cfg=TriggersConfig(max_actions_per_pulse=3))
    engine.fire(mob, "speech", None, "x")  # type: ignore[arg-type]
    assert len(done) == 3


def test_depth_limit_stops_loops(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un'azione che fa riscattare lo stesso trigger si ferma alla profondita' massima."""
    mob = FakeMob(trig(), cfg=TriggersConfig(max_depth=2))
    count = []
    engine.new_pulse()
    monkeypatch.setattr("pachimud.command.registry.execute_command", lambda m, *a: (count.append(1), engine.fire(m, "speech", None, "x")))  # type: ignore[arg-type]
    engine.fire(mob, "speech", None, "x")  # type: ignore[arg-type]
    assert len(count) == 2


def test_disabled_switch(done: list[tuple[str, ...]]) -> None:
    assert not engine.fire(FakeMob(trig(), cfg=TriggersConfig(enabled=False)), "speech", None, "x")  # type: ignore[arg-type]
    assert done == []


def test_give_matches_vnum_or_keyword() -> None:
    item = NS(vnum=42, keywords="spada lunga")
    assert engine.matches(Trigger(type="give", argument="42", actions=["say x"]), item=item)  # type: ignore[arg-type]
    assert engine.matches(Trigger(type="give", argument="spa", actions=["say x"]), item=item)  # type: ignore[arg-type]
    assert not engine.matches(Trigger(type="give", argument="7", actions=["say x"]), item=item)  # type: ignore[arg-type]


def test_chance(done: list[tuple[str, ...]], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine, "randint", lambda a, b: 50)
    assert not engine.fire(FakeMob(trig(type="random", chance=10)), "random")  # type: ignore[arg-type]
    assert engine.fire(FakeMob(trig(type="random", chance=60)), "random")  # type: ignore[arg-type]


def test_loader_to_mob_keeps_triggers() -> None:
    from pachimud.mob.mob import Mob
    from pachimud.mob.schema.loader_mob import LoaderMob

    proto = LoaderMob(vnum=1, keywords="g", short_description="g", long_description="g", detailed_description="g", level=1, thac0=20,
                      armor_class=1, hp_dice="1d8+1", damage_dice="1d4+0", triggers=[trig(type="greet")])
    assert Mob.from_proto(proto).triggers[0].type == "greet"


def test_death_trigger_runs_with_mob_standing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un mob morente (MORTAL) non puo' parlare: per il trigger `death` torna in piedi (come ROM)."""
    from pachimud.character.creature import Creature
    from pachimud.character.enums import Position

    seen: list[Position] = []
    mob = NS(is_mob=True, room=NS(is_void=False, flags=[]), position=Position.MORTALLY_WOUNDED)
    monkeypatch.setattr("pachimud.fight.nodeath.saved_by_room", lambda v: False)
    monkeypatch.setattr(engine, "fire", lambda m, *a, **k: (seen.append(m.position), (_ for _ in ()).throw(RuntimeError("stop")))[0])
    with pytest.raises(RuntimeError):
        Creature.die(mob, None)  # type: ignore[arg-type]
    assert seen == [Position.STANDING]


def test_greet_fires_after_room_is_shown(monkeypatch: pytest.MonkeyPatch) -> None:
    """Il saluto del mob arriva dopo la descrizione della stanza, non prima."""
    from pachimud.character.creature import Creature

    order: list[str] = []
    room = NS(is_void=False, enter=lambda c, d: True)
    me = NS(srv=NS(room=lambda v: room), room=NS(is_void=True), followers=[], is_mob=True, affects={}, ridden_by=None, mounted_on=None, player=NS(show_room=lambda moved: order.append("show")))
    monkeypatch.setattr(engine, "greet", lambda r, w: order.append("greet"))
    Creature.move_to_room(me, 1)  # type: ignore[arg-type]
    assert order == ["show", "greet"]


# --- fase 2: altri eventi, if/else, oggetti e stanze ---


class Body(FakeMob):
    """Un mob con punti ferita, per `hitprcnt` e le condizioni."""

    def __init__(self, *triggers: Trigger, hp: int = 100) -> None:
        super().__init__(*triggers)
        self.hit_points_current, self.hit_points_max, self.fired_triggers = hp, 100, set()
        self.level, self.race_id, self.class_id, self.gender, self.inventory, self.equipped = 5, "elfo", "mago", "male", [], {}
        self.levels = {"mago": 5}


def test_new_types_and_arguments_are_validated() -> None:
    for t in ("fight", "hitprcnt", "act", "tell", "bribe", "get", "drop", "wear", "enter", "exit"):
        Trigger(type=t, argument="30" if t in ("hitprcnt", "bribe") else "", actions=["say x"])  # type: ignore[arg-type]
    for t, arg in (("hitprcnt", ""), ("hitprcnt", "101"), ("bribe", "abc"), ("bribe", "0")):
        with pytest.raises(ValidationError):
            Trigger(type=t, argument=arg, actions=["say x"])  # type: ignore[arg-type]


def test_tell_and_act_match_like_speech_and_bribe_by_amount() -> None:
    assert engine.matches(Trigger(type="tell", argument="aiuto", actions=["say x"]), "mi serve aiuto")
    assert engine.matches(Trigger(type="act", argument="p ti strattona", actions=["say x"]), "Gino ti strattona per richiamare")
    bribe = Trigger(type="bribe", argument="100", actions=["say x"])
    assert engine.matches(bribe, "100") and engine.matches(bribe, "250") and not engine.matches(bribe, "99")


def test_bribe_fight_only_first_fires(done: list[tuple[str, ...]]) -> None:
    mob = FakeMob(trig(type="bribe", argument="1000", actions=["say ricco"]), trig(type="bribe", argument="1", actions=["say povero"]))
    engine.fire(mob, "bribe", NS(name="Luca"), "5000")  # type: ignore[arg-type]
    assert done == [("say", "ricco")]


def test_hitprcnt_once_per_fight(done: list[tuple[str, ...]]) -> None:
    mob = Body(trig(type="hitprcnt", argument="35", actions=["flee"]), hp=50)
    assert not engine.fire(mob, "hitprcnt")  # type: ignore[arg-type]
    mob.hit_points_current = 30
    assert engine.fire(mob, "hitprcnt") and not engine.fire(mob, "hitprcnt")  # type: ignore[arg-type]
    assert done == [("flee",)]
    mob.fired_triggers.clear()
    assert engine.fire(mob, "hitprcnt")  # type: ignore[arg-type]


def test_act_does_not_retrigger_own_actions(monkeypatch: pytest.MonkeyPatch) -> None:
    mob = Body(trig(type="act", argument="ciao", actions=["say ciao"]))
    count: list[int] = []
    engine.new_pulse()
    monkeypatch.setattr("pachimud.command.registry.execute_command", lambda m, *a: (count.append(1), engine.act(m, "{c}ciao{x}")))  # type: ignore[arg-type]
    monkeypatch.setattr(engine, "_awake", lambda m: True)
    engine.act(mob, "{c}Luca dice ciao{x}")  # type: ignore[arg-type]
    assert count == [1]


def test_act_knows_who_did_it(done: list[tuple[str, ...]], monkeypatch: pytest.MonkeyPatch) -> None:
    mob = Body(trig(type="act", actions=["say Ciao $n"]))
    monkeypatch.setattr(engine, "_awake", lambda m: True)
    with engine.acting(NS(name="Luca")):  # type: ignore[arg-type]
        engine.act(mob, "Luca saluta")  # type: ignore[arg-type]
    engine.act(mob, "Un rumore")  # type: ignore[arg-type]  # senza autore `$n` resta vuoto
    assert done == [("say", "Ciao", "Luca"), ("say", "Ciao")]


def ifb(cond: dict[str, Any], then: list[Any], other: list[Any] | None = None) -> dict[str, Any]:
    return {"if": cond, "then": then, **({"else": other} if other else {})}


def test_if_else_branches(done: list[tuple[str, ...]]) -> None:
    mob = Body(trig(actions=[ifb({"level": ">= 10"}, ["say forte"], ["say debole"]), ifb({"race": "elfo", "class": "mago", "sex": "male"}, ["say mago"])]))
    mob.level = 20  # il mob e' anche chi ha causato l'evento
    engine.fire(mob, "speech", mob, "x")  # type: ignore[arg-type]
    assert done == [("say", "forte"), ("say", "mago")]
    done.clear()
    mob.level = 3
    engine.fire(mob, "speech", mob, "x")  # type: ignore[arg-type]
    assert done == [("say", "debole"), ("say", "mago")]


def test_if_conditions(monkeypatch: pytest.MonkeyPatch) -> None:
    mob = Body(hp=40)
    mob.inventory = [NS(vnum=7, keywords="spada lunga")]
    ctx = engine.Ctx(mob, mob, "", None, None)  # type: ignore[arg-type]
    from pachimud.trigger.schema import Condition

    def c(**kw: Any) -> bool:
        return engine.check(Condition(**kw), ctx)

    assert c(hp="< 50", who="i") and not c(hp=">= 50") and c(carries="spa") and c(carries="7") and not c(carries="ascia")
    assert not c(is_player=True) and c(is_player=False) and not c(class_="guerriero") and c(level=5) and not c(level="!= 5")
    assert not c(foo=1)  # condizione sconosciuta: falsa a runtime, la segnala validate
    monkeypatch.setattr(engine, "randint", lambda a, b: 50)
    assert c(chance=60) and not c(chance=40)


def test_if_depth_limit() -> None:
    from pachimud.trigger.schema import MAX_IF_DEPTH

    deep: Any = ["say x"]
    for _ in range(MAX_IF_DEPTH + 1):
        deep = [ifb({"chance": 50}, deep)]
    with pytest.raises(ValidationError):
        Trigger(type="speech", actions=deep)
    Trigger(type="speech", actions=deep[0]["then"])  # MAX_IF_DEPTH livelli: va bene


def test_object_and_room_triggers_echo(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, str]] = []
    luca = NS(name="Luca", message=lambda t: seen.append(("luca", t)))
    bob = NS(name="Bob", message=lambda t: seen.append(("bob", t)))
    room = NS(characters_present=[luca, bob])
    spada = NS(short_description="una spada", proto=NS(scripts=[Trigger(type="get", actions=["mpechoat Brilla $o!", "mpechoaround $n sfiora $i.", "mpecho Un lampo."])]))
    engine.new_pulse()
    assert engine.fire(spada, "get", luca, item=spada, room=room)  # type: ignore[arg-type]
    assert seen == [("luca", "Brilla una spada!"), ("bob", "Luca sfiora una spada."), ("luca", "Un lampo."), ("bob", "Un lampo.")]
    seen.clear()
    spada.proto.scripts = [Trigger(type="get", actions=["mpechoat $n Sei ferito."])]
    engine.new_pulse()
    engine.fire(spada, "get", luca, item=spada, room=room)  # type: ignore[arg-type]
    assert seen == [("luca", "Sei ferito.")]  # il $n iniziale e' il bersaglio, non fa parte del testo
    stanza = NS(name="Cella", triggers=[Trigger(type="enter", actions=["mpecho Gela il sangue."])])
    seen.clear()
    assert engine.fire(stanza, "enter", luca, room=room) and not engine.fire(stanza, "exit", luca, room=room)  # type: ignore[arg-type]
    assert len(seen) == 2


def test_loaders_keep_object_and_room_triggers() -> None:
    from pachimud.object.schema.loader_object import LoaderObjectsFile
    from pachimud.zone.room.room import Room
    from pachimud.zone.room.schema.loader_room import RoomProto

    t = {"type": "enter", "actions": ["mpecho x"]}
    assert Room.load_from_proto(RoomProto(vnum=1, name="a", description="b", triggers=[t])).triggers[0].type == "enter"  # type: ignore[list-item]
    objs = LoaderObjectsFile(objects=[{"vnum": 1, "keywords": "a", "short_description": "a", "long_description": "a", "object_type": "TRASH",  # type: ignore[list-item]
                                       "scripts": [{"type": "get", "actions": ["mpecho x"]}]}])
    assert objs.objects[0].scripts[0].type == "get"


def test_yaml_numbers_are_accepted_as_argument_and_carries() -> None:
    """`argument: 50` e `carries: 90020` (interi in YAML) non devono essere rifiutati."""
    assert Trigger(type="hitprcnt", argument=50, actions=[{"if": {"carries": 90020}, "then": ["say x"]}]).argument == "50"  # type: ignore[arg-type]


def test_mob_with_triggers_sees_socials(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un social arriva al mob con trigger (anche se non e' un giocatore): `act` scatta sul testo."""
    from pachimud.social.actions import _say

    seen: list[str] = []
    mob = NS(player=None, triggers=[trig()], srv=NS(cfg=NS(default_language="en")), message=seen.append)
    social = NS(text=lambda key, lang, default="en": "$n smiles happily.", hide=False)
    monkeypatch.setattr("pachimud.social.actions.seen_as", lambda to, who: who.name)
    _say(social, "others_no_arg", mob, NS(name="Ann"))  # type: ignore[arg-type]
    assert seen == ["Ann smiles happily."]


@pytest.mark.parametrize(("sex", "expected"), [("MALE", "male"), ("FEMALE", "female"), ("NEUTRAL", "other"), ("BOTH", "other")])
def test_sex_condition_on_real_creature(sex: str, expected: str) -> None:
    """`sex` guarda `Creature.gender` vero (non un finto): maschio, femmina, altro (neutro e both)."""
    from pachimud.character.creature import Creature
    from pachimud.character.enums import Sex

    c = Creature(name="x", sex=Sex[sex])
    ctx = engine.Ctx(c, c, "", None, None)  # type: ignore[arg-type]
    got = {g for g in ("male", "female", "other") if engine.check(Condition(sex=g), ctx)}  # type: ignore[arg-type]
    assert got == {expected}


# --- F9.2: variabili di stato, mptransfer di gruppo, MP per oggetti e stanze, nuovi eventi, mob come attori ---

from test_mob_alive import mob as make_mob, player as make_player, world  # noqa: E402,F401 - fixture: tre stanze in fila
from test_trigger_world import mp  # noqa: E402,F401 - fixture: mob, giocatore e server minimo per i comandi MP


def test_state_variables_set_add_unset_and_conditions(mp: Any) -> None:
    mp.run("mpset stato aperto", "mpadd visite 2", "mpadd visite -1", "mpset frase ciao a tutti")
    assert mp.boss.trigger_vars == {"stato": "aperto", "visite": "1", "frase": "ciao a tutti"}
    ctx = engine.Ctx(mp.boss, mp.hero, "", None, mp.boss.room, mp.world.srv)
    assert engine.check(Condition(var={"stato": "aperto", "visite": ">= 1"}), ctx)  # type: ignore[arg-type]
    assert not engine.check(Condition(var={"visite": "> 1"}), ctx)  # type: ignore[arg-type]
    assert not engine.check(Condition(var={"stato": "chiuso"}), ctx)  # type: ignore[arg-type]
    assert engine.check(Condition(var={"mai": ""}), ctx)  # type: ignore[arg-type]
    assert engine.expand("dice ${frase} (${mai}) $$", mp.boss, None, "", None) == "dice ciao a tutti () $"
    mp.run("mpunset stato", "mpset 5")  # `mpset 5` senza valore: sintassi errata, scartata
    assert "stato" not in mp.boss.trigger_vars


def test_state_variables_are_capped() -> None:
    owner = NS(name="x")
    for n in range(engine.MAX_VARS + 5):
        engine.set_var(owner, f"v{n}", "y" * 500)
    assert len(owner.trigger_vars) == engine.MAX_VARS and len(owner.trigger_vars["v0"]) == engine.MAX_VALUE  # type: ignore[attr-defined]


def test_mptransfer_all_and_group(mp: Any) -> None:
    w = mp.world
    friend, stranger = make_player(w, 1, name="Amico"), make_player(w, 1, name="Estraneo")
    for p in (friend, stranger):
        p.player.show_room = lambda moved=False: None
    mp.hero.grouped, friend.grouped, friend.following = True, True, mp.hero
    mp.hero.followers.append(friend)
    mp.run("mptransfer group 3")
    assert mp.hero.room is friend.room is w.rooms[3] and stranger.room is w.rooms[1]


def test_mptransfer_all(mp: Any) -> None:
    w = mp.world
    stranger = make_player(w, 1, name="Estraneo")
    stranger.player.show_room = lambda moved=False: None
    mp.run("mptransfer all 2")
    assert stranger.room is w.rooms[2] and mp.hero.room is w.rooms[2] and mp.boss.room is w.rooms[1]


def test_mp_commands_for_rooms_and_objects(mp: Any) -> None:
    w = mp.world
    room = w.rooms[1]
    room.triggers = [trig(type="enter", actions=["mptransfer all 2", "mpload obj 60", "mpset visto si", "mpat 3 mpecho laggiu"])]
    far = make_player(w, 3, name="Lontano")
    engine.new_pulse()
    assert engine.fire(room, "enter", mp.hero, room=room, srv=w.srv)
    assert mp.hero.room is w.rooms[2] and len(room.objects_present) == 1 and room.trigger_vars == {"visto": "si"} and far.said == ["laggiu"]
    pozzo = NS(short_description="un pozzo", contents=[], proto=NS(scripts=[trig(type="get", actions=["mppurge self", "mpload obj 60", "mpgoto 2"])]))
    engine.new_pulse()
    assert engine.fire(pozzo, "get", mp.hero, item=pozzo, room=room, srv=w.srv)  # type: ignore[arg-type]
    assert len(room.objects_present) == 2  # `mppurge self` e `mpgoto` sono scartati per un oggetto, `mpload` no


def test_new_event_types_are_for_mobs_only() -> None:
    from pachimud.trigger.schema import OWNER_TYPES

    assert all(t in OWNER_TYPES["mob"] for t in ("all_greet", "entry", "command"))
    assert not any(t in (*OWNER_TYPES["room"], *OWNER_TYPES["object"]) for t in ("all_greet", "entry", "command"))
    with pytest.raises(ValidationError):
        Trigger(type="command", actions=["say x"])  # type: ignore[arg-type]


def test_all_greet_entry_and_mob_actors(mp: Any) -> None:
    w = mp.world
    servo = make_mob(w, 1, name="Servo")
    mp.boss.triggers[:] = [Trigger(type="all_greet", actions=["say Benvenuto $n"]), Trigger(type="greet", actions=["say sbagliato"])]
    servo.triggers[:] = [Trigger(type="entry", actions=["say Eccomi"])]
    engine.new_pulse()
    engine.greet(w.rooms[1], servo)  # un mob che entra: all_greet scatta (anche per un mob) e al suo posto greet; il suo entry scatta
    assert ("Capo", "say", "Benvenuto", "Servo") in mp.cmds and ("Servo", "say", "Eccomi") in mp.cmds
    assert not any("sbagliato" in c for c in mp.cmds)
    mp.boss.triggers[:] = [Trigger(type="greet", actions=["say sbagliato"])]
    engine.greet(w.rooms[1], servo)  # greet e' solo per i giocatori
    assert mp.cmds[-1] == ("Servo", "say", "Eccomi")


def test_command_trigger_and_block(mp: Any) -> None:
    w = mp.world
    mp.boss.triggers[:] = [Trigger(type="command", argument="north east", actions=["say Fermo $n: $t"])]
    engine.new_pulse()
    assert not engine.command(w.rooms[1], mp.hero, "north", ["x"])  # scatta, ma senza block il comando prosegue
    assert mp.cmds == [("Capo", "say", "Fermo", "Eroe:", "north", "x")]
    mp.cmds.clear()
    assert not engine.command(w.rooms[1], mp.hero, "look", [])
    assert mp.cmds == []
    mp.boss.triggers[:] = [Trigger(type="command", argument="north", block=True, actions=["say No"])]
    assert engine.command(w.rooms[1], mp.hero, "north", [])


def test_mob_actor_fires_give_and_speech(mp: Any) -> None:
    servo = make_mob(mp.world, 1, name="Servo")
    mp.boss.triggers[:] = [Trigger(type="give", actions=["say Grazie $n"]), Trigger(type="speech", argument="ciao", actions=["say Ciao $n"])]
    engine.new_pulse()
    assert engine.fire(mp.boss, "give", servo, item=NS(vnum=1, keywords="x", short_description="x"))  # type: ignore[arg-type]
    engine.say(mp.world.rooms[1], servo, "ciao a tutti")
    assert mp.cmds == [("Capo", "say", "Grazie", "Servo"), ("Capo", "say", "Ciao", "Servo")]
    assert engine.check(Condition(is_player=False), engine.Ctx(mp.boss, servo, "", None, None))  # type: ignore[arg-type]


# --- F10.3: init, reset, hour ---


def test_init_reset_hour_types_and_argument() -> None:
    from pachimud.trigger.schema import OWNER_TYPES

    assert all(t in OWNER_TYPES["mob"] and t in OWNER_TYPES["room"] for t in ("init", "reset", "hour"))
    assert "init" in OWNER_TYPES["object"] and "reset" in OWNER_TYPES["object"] and "hour" not in OWNER_TYPES["object"]
    for bad in ("0", "25", "x"):
        with pytest.raises(ValidationError):
            Trigger(type="hour", argument=bad, actions=["say x"])
    assert engine.matches(Trigger(type="hour", argument="24", actions=["say x"]), "0")
    assert engine.matches(Trigger(type="hour", argument="6", actions=["say x"]), "6")
    assert not engine.matches(Trigger(type="hour", argument="6", actions=["say x"]), "7")
    assert engine.matches(Trigger(type="hour", argument="-1", actions=["say x"]), "13") and engine.matches(Trigger(type="hour", actions=["say x"]), "13")


def test_zone_event_and_hour_fire_on_zone_things() -> None:
    seen: list[str] = []
    room = NS(vnum=1, is_void=False, characters_present=[NS(message=seen.append)], objects_present=[], contents=[],
              triggers=[Trigger(type="init", actions=["mpecho stanza init"]), Trigger(type="init", actions=["mpecho secondo"]),
                        Trigger(type="reset", actions=["mpecho stanza reset"]), Trigger(type="hour", argument="6", actions=["mpecho alba"])])
    lamp = NS(vnum=7, short_description="lampada", contents=[], proto=NS(scripts=[Trigger(type="reset", actions=["mpecho lampada"])]))
    room.objects_present.append(lamp)
    mob = NS(instance_id="m1", name="Gino", is_mob=True, room=room, srv=None, inventory=[], equipped={}, characters_present=[],
             triggers=[Trigger(type="reset", actions=["mpecho mob reset"]), Trigger(type="hour", actions=["mpecho tic"])])
    srv = NS(cfg=NS(triggers=None), mob_manager=NS(mobs={"m1": mob}), object_manager=NS(objects_protos={7: lamp.proto}),
             zone_manager=NS(rooms={1: room}), pcs={})
    zone = NS(rooms={1: room}, mobs={"m1": mob, "gone": NS(instance_id="gone", room=room, triggers=[])})
    engine.new_pulse()
    engine.zone_event(srv, zone, "init")
    assert seen == ["stanza init"]  # solo il primo init della stanza
    seen.clear()
    engine.zone_event(srv, zone, "reset")
    assert sorted(seen) == ["lampada", "mob reset", "stanza reset"]
    seen.clear()
    engine.world_hour(srv, 6)
    assert sorted(seen) == ["alba", "tic"]
    seen.clear()
    engine.world_hour(srv, 7)
    assert seen == ["tic"]


def test_random_character_variables(mp: Any) -> None:
    """`$r` e' sempre un giocatore, `$R` anche un mob; sono scelti una volta sola per azione; senza nessuno sono vuoti."""
    servo = make_mob(mp.world, 1, name="Servo")
    for _ in range(20):
        assert engine.expand("$r $r", mp.boss, None, "", None) == "Eroe Eroe"
    seen = {engine.expand("$R", mp.boss, None, "", None) for _ in range(60)}
    assert seen == {"Eroe", "Servo"}
    mp.hero.room.characters_present.remove(mp.hero)
    assert engine.expand("[$r]", mp.boss, None, "", None) == "[]"


def test_random_variable_is_known_to_validate() -> None:
    from pachimud.trigger.schema import VARIABLES

    assert "r" in VARIABLES and "R" in VARIABLES


def test_mp_new_commands_syntax() -> None:
    from pachimud.trigger import mpcommands

    for name, args in [("mpdamage", ["$n", "3d5", "no_scrap", "DANNO_DA_FUOCO"]), ("mpdamage", ["all", "10d1"]), ("mpheal", ["$n", "2d4"]),
                       ("mpgiveexp", ["$n", "100", "gdiv"]), ("mpgivemoney", ["$n", "50"]), ("mpcast", ["'missile", "magico'", "$n"]), ("mpcast", ["sleep"])]:
        assert mpcommands.parse(name, args)[0] is None, (name, args)
    for name, args in [("mpdamage", ["$n"]), ("mpdamage", ["$n", "x"]), ("mpdamage", ["$n", "1d4", "DANNO_DA_BOH"]), ("mpheal", ["$n", "1d4", "x"]),
                       ("mpgiveexp", ["$n", "-5"]), ("mpgivemoney", ["$n", "5", "tutti"]), ("mpcast", [])]:
        assert mpcommands.parse(name, args)[0] is not None, (name, args)


def test_mpdamage_and_mpheal(mp: Any) -> None:
    other = make_player(mp.world, 1, name="Altro")
    mp.run("mpdamage $n 1d1")
    assert (mp.hero.hit_points_current, other.hit_points_current) == (49, 50)
    mp.run("mpdamage all 2d1 DANNO_DA_FUOCO", "mpdamage gruppo 100d1")  # gruppo: $n non e' in gruppo, nessuno
    assert (mp.hero.hit_points_current, other.hit_points_current, mp.boss.hit_points_current) == (47, 48, 50)
    mp.run("mpheal $n 100d1")
    assert mp.hero.hit_points_current == 50  # non oltre il massimo
    mp.hero.srv.start_room = 1  # `die()` rimette il giocatore nella stanza iniziale
    mp.run("mpdamage $n 1000d1")
    assert not mp.hero.is_dead and mp.hero.hit_points_current == 25  # muore e rinasce a meta' dei PF (5.9.3: fino al livello 20)
    assert other.hit_points_current == 48


def test_mpdamage_skips_immortals(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pachimud.character.saving.is_immortal", lambda c: c is mp.hero)
    mp.run("mpdamage $n 5d1")
    assert mp.hero.hit_points_current == 50


def test_mpgivemoney_and_mpgiveexp(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    gained: list[tuple[str, int]] = []
    monkeypatch.setattr("pachimud.character.leveling.gain_exp", lambda ch, n: gained.append((ch.name, n)))
    friend = make_player(mp.world, 1, name="Amico")
    mp.hero.grouped, friend.grouped, friend.following = True, True, mp.hero
    mp.hero.followers.append(friend)
    mp.run("mpgivemoney $n 100")
    assert (mp.hero.gold, friend.gold) == (100, 0) and mp.hero.said == ["trigger.money"]
    mp.run("mpgivemoney $n 100 gdiv", "mpgiveexp $n 30 gmul")
    assert (mp.hero.gold, friend.gold) == (150, 50) and sorted(gained) == [("Amico", 30), ("Eroe", 30)]
    gained.clear()
    mp.run("mpgiveexp $n 40 single", "mpgiveexp Capo 40")  # un mob non riceve esperienza
    assert gained == [("Eroe", 40)]


def test_mpgive_is_capped_and_rejects_bad_numbers(mp: Any, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    """Un MUDProg sbagliato non da' miliardi: oltre `triggers.max_give_exp|money` il valore si taglia (con un avviso che dice chi); i
    numeri negativi o non numerici non danno nulla."""
    gained: list[int] = []
    monkeypatch.setattr("pachimud.character.leveling.gain_exp", lambda ch, n: gained.append(n))
    mp.boss.srv.cfg = NS(triggers=TriggersConfig(max_give_exp=1000, max_give_money=500))
    mp.boss.vnum = 77
    with caplog.at_level("WARNING", logger="pachimud.trigger.mpcommands"):
        mp.run("mpgivemoney $n 9999999999", "mpgiveexp $n 5000000000 gmul", "mpgivemoney $n -5", "mpgiveexp $n -100", "mpgivemoney $n 1e9",
               "mpgivemoney $n ²")
    assert mp.hero.gold == 500 and gained == [1000]
    capped = [r.getMessage() for r in caplog.records if "tetto" in r.getMessage()]
    assert len(capped) == 2 and all("mob 77" in m and "Capo" in m for m in capped), capped
    assert sum("non eseguibile" in r.getMessage() for r in caplog.records) == 4  # -5, -100, 1e9, ²: rifiutati con un avviso
    with pytest.raises(ValidationError):
        TriggersConfig(max_give_money=3_000_000_000)  # oltre l'intero a 32 bit della colonna del database


def test_mp_numbers_are_ascii_digits() -> None:
    """'²' e' una cifra per `isdigit` ma `int()` la rifiuta: `parse` (anche di `validate`) non deve alzare ValueError."""
    from pachimud.trigger import mpcommands

    for name, args in [("mpgoto", ["²"]), ("mpopen", ["1", "2", "²"]), ("mpclose", ["¹", "2"]), ("mptransfer", ["$n", "³"]), ("mpat", ["²", "say"]),
                       ("mpload", ["mob", "²"]), ("mpposition", ["self", "²"])]:
        assert mpcommands.parse(name, args)[0] is not None, (name, args)


def test_validate_warns_when_mpgive_exceeds_the_cap() -> None:
    from pathlib import Path

    from pachimud.content import triggercheck, validate

    report = validate.Report(triggers=TriggersConfig(max_give_exp=100))
    acts = ["mpgiveexp $n 100", "mpgiveexp $n 101 gmul", "mpgivemoney $n 2000000"]
    triggercheck.check_actions(report, "x", "mob", acts, Path("f.yaml"), lambda *k: 1, ("triggers", 0, "actions"), {}, {}, {})  # type: ignore[arg-type]
    assert [(i.level, i.code) for i in report.issues] == [("warning", "trigger-give-capped")] * 2  # 101 px e 2.000.000 monete (tetto predefinito 1.000.000)


def test_mpcast_is_for_mobs_and_casts_with_target(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.trigger.schema import MOB_ONLY_MP

    assert "mpcast" in MOB_ONLY_MP
    seen: list[tuple[str, Any]] = []
    skill = NS(targets=["CHAR_ROOM", "FIGHT_VICT"], min_position="SITTING", violent=False, message=lambda k: None, skill_id="x")
    monkeypatch.setattr("pachimud.skill.casting.find_spell", lambda mgr, words: (skill, ()) if words == ("missile", "magico") else (None, words))
    monkeypatch.setattr("pachimud.skill.casting.say_spell", lambda ch, sk: None)
    monkeypatch.setattr("pachimud.skill.casting.cast_level", lambda ch: 12)
    monkeypatch.setattr("pachimud.skill.casting.run_effects", lambda sk, ch, target, level: seen.append((target.name, level)))
    mp.boss.srv.skill_manager = NS()
    mp.run("mpcast 'missile magico' Eroe", "mpcast 'boh' Eroe", "mpcast 'missile magico' Nessuno", "mpcast 'missile magico'")
    assert seen == [("Eroe", 12)]  # senza bersaglio ne' combattimento non parte; neanche una magia o un bersaglio che non esistono
    mp.boss.fighting = mp.hero
    mp.run("mpcast 'missile magico'")
    assert seen[-1] == ("Eroe", 12) and len(seen) == 2


def test_validate_new_mp_commands() -> None:
    from pathlib import Path

    from pachimud.content import triggercheck, validate

    def codes(kind: str, *actions: str) -> list[str]:
        report = validate.Report()
        triggercheck.check_actions(report, "x", kind, list(actions), Path("f.yaml"), lambda *k: 1, ("triggers", 0, "actions"), {}, {}, {})  # type: ignore[arg-type]
        return [i.code for i in report.issues]

    assert codes("mob", "mpdamage $n 2d6 DANNO_DA_FUOCO", "mpheal $i 1d4", "mpgiveexp $n 10 gdiv", "mpgivemoney $n 5", "mpcast 'sleep' $n", "say $r $R") == []
    assert codes("object", "mpdamage $n 2d6", "mpgivemoney $n 5") == []
    assert codes("room", "mpcast 'sleep' $n") == ["trigger-command-unknown"]
    assert codes("mob", "mpdamage $n boh", "mpgiveexp $n 5 tutti") == ["trigger-command-invalid"] * 2


def test_validate_accepts_variables_where_mp_commands_want_numbers() -> None:
    """Un argomento con `${var}` o `$x` diventa un numero solo in gioco (`expand` prima di `parse`): `validate` lo accetta; i numeri
    scritti restano controllati (sintassi, vnum esistenti, tetto `trigger-give-capped`), e cosi' gli errori che non sono di sintassi."""
    from pathlib import Path

    from pachimud.content import triggercheck, validate

    def codes(*actions: str) -> list[str]:
        report = validate.Report(triggers=TriggersConfig(max_give_exp=100))
        triggercheck.check_actions(report, "x", "mob", list(actions), Path("f.yaml"), lambda *k: 1, ("triggers", 0, "actions"), {}, {},
                                {"room": {3001: 1}, "quest": {}})  # type: ignore[arg-type]
        return [i.code for i in report.issues]

    assert codes("mpgivemoney $n ${premio}", "mpgiveexp $n ${px} gmul", "mpadd conto ${passo}", "mpgoto ${stanza}", "mpdamage $n ${dadi}d6",
                 "mpposition $n ${pos}", "mptransfer $n ${stanza}", "mpopen 3001 ${stanza} 2", "mpgivemoney $n $t", "mpquest give $n ${q}") == []
    assert codes("mpgivemoney $n ${premio}x", "mpgiveexp $n 5 ${modo}x", "mpforce $n ${cosa}") == ["trigger-command-invalid"] * 3
    assert codes("mpopen 9999 ${stanza} 2", "mpgiveexp ${chi} 101") == ["trigger-room-missing", "trigger-give-capped"]


def test_new_conditions(mp: Any) -> None:
    w = mp.world
    far = make_player(w, 3, name="Lontano", gold=200, alignment=-400)
    w.srv.pcs.update({1: NS(character=far), 2: NS(character=mp.hero)})
    ctx = engine.Ctx(mp.boss, mp.hero, "", None, w.rooms[1], w.srv)
    far_ctx = engine.Ctx(mp.boss, far, "", None, w.rooms[1], w.srv)

    def ok(c: engine.Ctx, **kw: Any) -> bool:
        return engine.check(Condition(**kw), c)

    assert ok(ctx, sameroom=True) and not ok(far_ctx, sameroom=True) and ok(far_ctx, sameroom=False)
    assert ok(ctx, cansee=True) and ok(far_ctx, ispresent="lontano") and ok(far_ctx, ispresent="lon") and not ok(far_ctx, ispresent="nessuno")
    assert ok(ctx, inroom=1) and ok(far_ctx, inroom=">= 3") and not ok(far_ctx, inroom=1) and ok(far_ctx, inroom=1, who="i")
    assert ok(ctx, position=8) and ok(ctx, position="> 5") and not ok(ctx, position=6)
    mp.hero.position = 6
    assert ok(ctx, position=6)
    assert ok(ctx, alignment="neutral") and ok(far_ctx, alignment="evil") and not ok(far_ctx, alignment="good")
    mp.hero.alignment = 900
    assert ok(ctx, alignment="good")
    assert ok(far_ctx, gold=">= 200") and not ok(ctx, gold="> 0")
    mp.hero.mana_current, mp.hero.move_current = 7, 0
    assert ok(ctx, mana="== 7", move=0, hit_points=">= 50")
    assert not ok(ctx, isimmort=True) and ok(ctx, isimmort=False)
    mp.hero.class_levels = {"mage": 60}
    assert ok(ctx, isimmort=True)


def test_cansee_false_when_actor_is_hidden(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pachimud.zone.room.room.can_see", lambda viewer, target: False)
    ctx = engine.Ctx(mp.boss, mp.hero, "", None, mp.world.rooms[1], mp.world.srv)
    assert engine.check(Condition(cansee=False), ctx) and not engine.check(Condition(cansee=True), ctx)
    assert not engine.check(Condition(ispresent="Eroe"), ctx)  # presente ma non visibile
    obj_ctx = engine.Ctx(NS(short_description="una palla"), mp.hero, "", None, mp.world.rooms[1], mp.world.srv)
    assert engine.check(Condition(cansee=True, sameroom=True), obj_ctx)  # un oggetto o una stanza "vedono" sempre


def test_new_condition_comparisons_are_validated() -> None:
    from pathlib import Path

    from pachimud.content import triggercheck, validate

    report = validate.Report()
    action = {"if": {"gold": "ricco", "position": "> 5", "alignment": "good"}, "then": ["mpecho x"]}
    from pachimud.trigger.schema import IfBlock

    triggercheck.check_actions(report, "x", "mob", [IfBlock.model_validate(action)], Path("f.yaml"), lambda *k: 1, ("triggers", 0, "actions"), {}, {}, {})  # type: ignore[arg-type]
    assert [(i.code, i.message) for i in report.issues] == [("trigger-condition-invalid", "x: 'gold: ricco' non e' un numero o un confronto (es. '>= 10')")]
    with pytest.raises(ValidationError):
        Condition(alignment="boh")  # type: ignore[arg-type]


def test_contains_operators_and_name_text_conditions(mp: Any) -> None:
    ctx = engine.Ctx(mp.boss, mp.hero, "Dammi UN aiuto!", None, mp.world.rooms[1], mp.world.srv)

    def ok(**kw: Any) -> bool:
        return engine.check(Condition(**kw), ctx)

    assert ok(name="eroe") and ok(name="/ ero") and not ok(name="!/ ero") and ok(name="!/ xyz") and ok(name="!= Gino") and not ok(name="!= EROE")
    assert ok(name="/ capo", who="i") and not ok(name="/ capo")
    assert ok(text="/ un aiuto") and not ok(text="!/ aiuto") and ok(text="!/ soldi") and not ok(text="aiuto")
    engine.set_var(mp.boss, "frase", "Ciao a tutti")
    assert ok(var={"frase": "/ a tut"}) and not ok(var={"frase": "!/ ciao"}) and ok(var={"frase": "!/ addio"}) and ok(var={"frase": "Ciao a tutti"})
    assert ok(var={"vuota": "!/ x"})  # non impostata: non contiene nulla


def test_or_block(mp: Any) -> None:
    ctx = engine.Ctx(mp.boss, mp.hero, "", None, mp.world.rooms[1], mp.world.srv)
    a, b = {"level": ">= 99"}, {"name": "/ ero"}
    assert engine.check(Condition.model_validate({"or": [a, b]}), ctx) and not engine.check(Condition.model_validate({"or": [a, {"name": "/ zzz"}]}), ctx)
    assert not engine.check(Condition.model_validate({"or": [b], "level": ">= 99"}), ctx)  # insieme alle altre chiavi: "e"
    nested = Condition.model_validate({"or": [a, {"or": [a, {"is_player": True}]}]})
    assert engine.check(nested, ctx)
    block = Trigger(type="speech", actions=[{"if": {"or": [a, b]}, "then": ["mpecho ok"], "else": ["mpecho no"]}])  # type: ignore[list-item]
    assert block.actions[0].if_.or_ is not None  # type: ignore[union-attr]
    with pytest.raises(ValidationError):
        Condition.model_validate({"or": []})


def test_validate_checks_inside_or() -> None:
    from pathlib import Path

    from pachimud.content import triggercheck, validate
    from pachimud.trigger.schema import IfBlock

    report = validate.Report()
    block = IfBlock.model_validate({"if": {"or": [{"level": ">= 3"}, {"boh": 1}, {"or": [{"gold": "x"}]}]}, "then": ["mpecho x"]})
    triggercheck.check_actions(report, "x", "mob", [block], Path("f.yaml"), lambda *k: len(k), ("t", 0), {}, {}, {})  # type: ignore[arg-type]
    assert sorted((i.code, i.line) for i in report.issues) == [("trigger-condition-invalid", 9), ("trigger-condition-unknown", 6)]


# --- F10.4 gruppo 1: eventi ---


def _obj_proto(*scripts: Trigger, vnum: int = 70) -> Any:
    return NS(vnum=vnum, keywords="borchia", short_description="una borchia", contents=[], instance_id=1, proto=NS(scripts=list(scripts)))


def _with_objects(mp: Any, *objs: Any) -> None:
    mp.world.srv.object_manager.objects_protos = {o.vnum: o.proto for o in objs}


def test_f104_event_types_per_owner() -> None:
    from pachimud.trigger.schema import OWNER_TYPES

    assert {"listen", "exit"} <= set(OWNER_TYPES["mob"]) and {"listen", "open", "rcommand", "exit"} <= set(OWNER_TYPES["room"])
    assert {"listen", "exit", "greet", "fight", "fightwashit", "wield", "throw", "remove", "put", "ocommand"} <= set(OWNER_TYPES["object"])
    for kind in ("ocommand", "rcommand", "open", "listen"):
        Trigger(type=kind, argument="i premo borchia", actions=["mpecho x"])  # type: ignore[arg-type]


def test_listen_fires_for_mobs_rooms_and_objects(mp: Any) -> None:
    gem = _obj_proto(Trigger(type="listen", argument="aiuto", actions=["mpecho Brilla"]))
    mp.boss.triggers[:] = [Trigger(type="listen", argument="aiuto", actions=["say Ho sentito $n"])]
    mp.world.rooms[1].triggers = [Trigger(type="listen", actions=["mpecho Eco"])]
    mp.world.rooms[1].objects_present.append(gem)
    _with_objects(mp, gem)
    seen: list[str] = []
    mp.hero.message = seen.append
    engine.new_pulse()
    engine.say(mp.world.rooms[1], mp.hero, "mi serve aiuto")
    assert ("Capo", "say", "Ho", "sentito", "Eroe") in mp.cmds
    assert sorted(seen) == ["Brilla", "Eco"]
    seen.clear()
    engine.say(mp.world.rooms[1], mp.hero, "niente")  # nessuna parola chiave: solo la stanza (senza argomento)
    assert seen == ["Eco"]


def test_exit_fires_for_mobs_rooms_and_objects(mp: Any) -> None:
    gem = _obj_proto(Trigger(type="exit", actions=["mpechoat $n Ti segue lo sguardo"]))
    mp.boss.triggers[:] = [Trigger(type="exit", actions=["say Addio $n"])]
    mp.world.rooms[1].triggers = [Trigger(type="exit", actions=["mpechoat $n Esci"])]
    mp.world.rooms[1].objects_present.append(gem)
    _with_objects(mp, gem)
    seen: list[str] = []
    mp.hero.message = seen.append
    engine.new_pulse()
    engine.leave(mp.world.rooms[1], mp.hero)
    assert ("Capo", "say", "Addio", "Eroe") in mp.cmds and sorted(seen) == ["Esci", "Ti segue lo sguardo"]


def test_greet_fires_for_objects(mp: Any) -> None:
    gem = _obj_proto(Trigger(type="greet", actions=["mpechoat $n Benvenuto da $O"]))
    mp.world.rooms[1].objects_present.append(gem)
    _with_objects(mp, gem)
    seen: list[str] = []
    mp.hero.message = seen.append
    engine.new_pulse()
    engine.greet(mp.world.rooms[1], mp.hero)
    assert seen == ["Benvenuto da una borchia"]


def test_fight_and_fightwashit_fire_for_worn_objects(mp: Any) -> None:
    ring = _obj_proto(Trigger(type="fight", actions=["mpechoat $n Colpisci con $O contro $T"]),
                      Trigger(type="fightwashit", actions=["mpechoat $w Colpito da $N, avversario $Z"]))
    mp.hero.equipped = {"finger": ring}
    seen: list[str] = []
    mp.hero.message = seen.append
    engine.new_pulse()
    engine.fight_objects(mp.hero, mp.boss, "fight", mp.hero)
    assert seen == ["Colpisci con una borchia contro Capo"]
    seen.clear()
    engine.fight_objects(mp.hero, mp.boss, "fightwashit", mp.hero)  # $n e' l'attaccante (mob), $w chi porta l'oggetto
    assert seen == ["Colpito da Capo, avversario Capo"]


def test_object_events_can_block_the_action(mp: Any) -> None:
    cursed = _obj_proto(Trigger(type="remove", actions=["block $n", "mpechoat $n Maledetto!"]), Trigger(type="put", actions=["mpechoat $n In $P?"]))
    mp.hero.equipped = {"finger": cursed}
    seen: list[str] = []
    mp.hero.message = seen.append
    engine.new_pulse()
    assert engine.fire_block(cursed, "remove", mp.hero, item=cursed, room=mp.hero.room, holder=mp.hero)
    assert seen == ["Maledetto!"]
    assert not engine.fire_block(cursed, "put", mp.hero, item=cursed, room=mp.hero.room, item2=NS(short_description="un sacco", keywords="sacco"))
    assert seen[-1] == "In un sacco?"  # `put` senza block: l'azione prosegue, `$P` e' il contenitore


def test_remove_function_stops_on_block(mp: Any) -> None:
    from pachimud.character import equipment as eq
    from pachimud.object.enums import ObjectWearPosition

    cursed = NS(vnum=70, keywords="anello", short_description="un anello", contents=[], instance_id=1, weight=1, affects={}, no_weight=False,
                proto=NS(scripts=[Trigger(type="remove", actions=["block $n"])], object_type="OTHER"))
    mp.hero.equipped = {ObjectWearPosition.WIELD: cursed}
    mp.hero.can_carry_number = lambda item: True  # type: ignore[method-assign]
    assert not eq.remove(mp.hero, ObjectWearPosition.WIELD) and mp.hero.equipped and not mp.hero.inventory


def test_open_room_event_matches_the_exit_key(mp: Any) -> None:
    room = mp.world.rooms[1]
    room.triggers = [Trigger(type="open", argument="assi", block=True, actions=["mpecho Gneeek"])]
    assert engine.fire_block(room, "open", mp.hero, "assi", room=room)
    assert not engine.fire_block(room, "open", mp.hero, "porta", room=room)


def test_ocommand_and_rcommand_match_start_or_anywhere(mp: Any) -> None:
    stud = _obj_proto(Trigger(type="ocommand", argument="i premo borchia", actions=["mpechoat $n Senti un rumore"]),
                      Trigger(type="ocommand", argument="p premo borchia", actions=["mpechoat $n Odi un rumore lontano"]))
    mp.world.rooms[1].objects_present.append(stud)
    mp.world.rooms[1].triggers = [Trigger(type="rcommand", argument="i premo borchia", block=True, actions=["mpecho Clic"])]
    _with_objects(mp, stud)
    seen: list[str] = []
    mp.hero.message = seen.append
    engine.new_pulse()
    assert engine.command(mp.world.rooms[1], mp.hero, "premo", ["borchia"])
    assert sorted(seen) == ["Clic", "Odi un rumore lontano", "Senti un rumore"]
    seen.clear()
    engine.new_pulse()
    assert not engine.command(mp.world.rooms[1], mp.hero, "fai", ["premo", "borchia"])  # `p` scatta ovunque, `i` solo all'inizio
    assert seen == ["Odi un rumore lontano"]


def test_command_trigger_sees_mob_commands(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.command import registry

    monkeypatch.undo()  # il vero `execute_command`, non quello della fixture
    ran: list[str] = []
    cmd = lambda ch, *a: ran.append(ch.name)  # noqa: E731
    cmd.name, cmd.aliases = "zzz", ()  # type: ignore[attr-defined]
    monkeypatch.setitem(registry.COMMANDS, "zzz", cmd)
    guard = make_mob(mp.world, 1, name="Guardia")
    guard.triggers[:] = [Trigger(type="command", argument="zzz", block=True, actions=["mpecho Alt"])]
    walker = make_mob(mp.world, 1, name="Ladro")
    seen: list[str] = []
    mp.hero.message = seen.append
    engine.new_pulse()
    registry.execute_command(walker, "zzz")
    assert ran == [] and seen == ["Alt"]  # il mob guardia ha visto e bloccato il comando di un altro mob
    registry.execute_command(guard, "zzz")  # chi ha il trigger non scatta per se' stesso
    assert ran == ["Guardia"]


# --- F10.4 gruppo 2: variabili e parole TUTTI/GRUPPO ---


def test_f104_subject_variables(mp: Any) -> None:
    friend = make_player(mp.world, 1, name="Amico Caro")
    mp.hero.grouped, friend.grouped, friend.following = True, True, mp.hero
    mp.hero.followers.append(friend)
    mp.boss.following = friend
    box = NS(short_description="un sacco", keywords="sacco rosso")
    item: Any = NS(vnum=1, short_description="una borchia", instance_id=77, keywords="borchia")
    ctx = engine.Ctx(mp.boss, friend, "ciao", item, mp.world.rooms[1], victim=mp.hero, item2=box)
    expand = lambda text: engine.expand(text, mp.boss, friend, "ciao", item, mp.world.rooms[1], ctx)  # noqa: E731
    assert expand("$n/$N/$D") == "Amico/Amico Caro/Amico Caro"
    assert expand("$i/$I") == "Capo/Capo"
    assert expand("$l/$L") == "Eroe/Eroe"  # il capogruppo di chi ha fatto scattare
    assert expand("$f/$F") == "Amico/Amico Caro"  # chi il mob segue
    assert expand("$T") == "Eroe" and expand("$t") == "ciao"  # `$t` resta il testo; `$T` il personaggio secondario
    assert expand("$o/$O/$p/$P") == "una borchia/una borchia/sacco/un sacco"
    assert expand("$@ $# $$") == "1 77 $"
    assert expand("[$c][$w][$z]") == "[][][Eroe]"


def test_holder_variables_distinguish_worn_and_carried(mp: Any) -> None:
    item: Any = NS(vnum=1, short_description="un anello", instance_id=1, keywords="anello")
    mp.hero.equipped = {"finger": item}
    ctx = engine.Ctx(item, None, "", item, mp.world.rooms[1], holder=mp.hero)
    assert engine.expand("$w/$W/[$c]", item, None, "", item, mp.world.rooms[1], ctx) == "Eroe/Eroe/[]"
    mp.hero.equipped, mp.hero.inventory = {}, [item]
    assert engine.expand("[$w]/$c/$C", item, None, "", item, mp.world.rooms[1], ctx) == "[]/Eroe/Eroe"


def test_echoat_targets_any_variable_and_group(mp: Any) -> None:
    friend = make_player(mp.world, 1, name="Amico")
    outsider = make_player(mp.world, 1, name="Estraneo")
    mp.hero.grouped, friend.grouped, friend.following = True, True, mp.hero
    mp.hero.followers.append(friend)
    seen: dict[str, list[str]] = {}
    for p in (mp.hero, friend, outsider):
        seen[p.name] = []
        p.message = seen[p.name].append
    engine.new_pulse()
    mp.boss.triggers[:] = [Trigger(type="speech", actions=["mpechoat $l Sei il capo", "mpechoat gruppo $n Gruppo!", "mpechoaround gruppo $n Gli altri", "mpechoaround $l Non capo"])]
    engine.fire(mp.boss, "speech", friend, "x")
    assert seen == {"Eroe": ["Sei il capo", "Gruppo!"], "Amico": ["Gruppo!", "Non capo"], "Estraneo": ["Gli altri", "Non capo"]}


def test_tutti_gruppo_forms_for_damage_transfer_force(mp: Any) -> None:
    from pachimud.trigger import mpcommands

    assert mpcommands.normalize("mpdamage", ["gruppo", "Eroe", "1d4"]) == ["group:Eroe", "1d4"]
    assert mpcommands.normalize("mpdamage", ["group", "1d4"]) == ["group", "1d4"]  # il gruppo di $n
    assert mpcommands.normalize("mptransfer", ["GRUPPO", "Eroe", "3"]) == ["group:Eroe", "3"]
    assert mpcommands.normalize("mpforce", ["gruppo", "Eroe", "say", "x"]) == ["group:Eroe", "say", "x"]
    for line in ("mpdamage tutti 1d4", "mpdamage gruppo $n 1d4", "mptransfer gruppo $n 3", "mpforce tutti say x", "mpforce gruppo $n say x"):
        name, *args = line.split()
        assert mpcommands.parse(name, list(args))[0] is None, line
    w = mp.world
    friend = make_player(w, 1, name="Amico")
    friend.player.show_room = lambda moved=False: None
    mp.hero.grouped, friend.grouped, friend.following = True, True, mp.hero
    mp.hero.followers.append(friend)
    sbirro = make_mob(w, 1, name="Sbirro")
    mp.run("mptransfer gruppo Amico 3", "mpforce tutti say Ok")
    assert mp.hero.room is friend.room is w.rooms[3]  # il gruppo di Amico, anche se `$n` e' Eroe
    assert ("Sbirro", "say", "Ok") in mp.cmds and sbirro.room is w.rooms[1]


def test_validate_knows_the_new_variables() -> None:
    from pathlib import Path

    from pachimud.content import triggercheck, validate

    report = validate.Report()
    acts = ["mpecho $N $D $I $T $O $p $P $l $L $f $F $c $C $w $W $z $Z $@ $#", "mpecho $y"]
    triggercheck.check_actions(report, "x", "object", acts, Path("f.yaml"), lambda *k: 1, ("scripts", 0, "actions"), {}, {}, {})  # type: ignore[arg-type]
    assert [i.message for i in report.errors if i.code == "trigger-variable-unknown"] == ["x: la variabile '$y' non esiste"]


# --- F10.4 gruppo 3: comandi MP ---


def _listen_all(*people: Any) -> dict[str, list[str]]:
    seen: dict[str, list[str]] = {}
    for p in people:
        seen[p.name] = []
        p.message = seen[p.name].append
    return seen


def test_wide_echoes_zone_world_nozone_asound(mp: Any) -> None:
    w = mp.world
    zone_a, zone_b = NS(rooms={1: w.rooms[1], 2: w.rooms[2]}), NS(rooms={3: w.rooms[3]})
    w.rooms[1].zone = w.rooms[2].zone = zone_a
    w.rooms[3].zone = zone_b
    here, near, far = mp.hero, make_player(w, 2, name="Vicino"), make_player(w, 3, name="Lontano")
    seen = _listen_all(here, near, far)
    for verb, who in (("mpechozone", {"Eroe", "Vicino"}), ("mpechoworld", {"Eroe", "Vicino", "Lontano"}), ("mpechoworldnozone", {"Lontano"}), ("mpasound", {"Eroe", "Vicino"})):
        for p in seen.values():
            p.clear()
        mp.run(f"{verb} un tuono")
        assert {n for n, got in seen.items() if got == ["Un tuono"]} == who, verb  # la prima lettera diventa maiuscola


def test_mpopen_and_mpclose(mp: Any) -> None:
    from pachimud.zone.room.enums import Direction

    r1 = mp.world.rooms[1]
    mp.run("mpclose 1 2")
    assert Direction.NORTH not in r1.exits
    mp.run("mpopen 1 3 1")
    assert r1.exits[Direction.EAST].target_vnum == 3
    mp.run("mpopen 1 2 1")  # c'e' gia' un'uscita a est: non la tocca
    assert r1.exits[Direction.EAST].target_vnum == 3
    mp.run("mpclose 1 3")
    assert r1.exits == {}


def _thing(vnum: int, keywords: str, kind: str = "OTHER") -> Any:
    return NS(vnum=vnum, keywords=keywords, short_description=f"un {keywords}", contents=[], instance_id=vnum, weight=1, affects={}, no_weight=False,
              proto=NS(object_type=kind, scripts=[]))


def test_mp_object_commands(mp: Any) -> None:
    from pachimud.object.enums import ObjectWearPosition as P

    boss, room = mp.boss, mp.world.rooms[1]
    boss.inventory, boss.equipped = [], {}
    sack, coin, apple, club = _thing(1, "sacco"), _thing(2, "moneta", "MONEY"), _thing(3, "mela"), _thing(4, "clava", "WEAPON")
    coin.gold = 7
    sack.contents.append(apple)
    room.objects_present.extend([sack, coin, club])
    mp.run("mpprendo moneta")
    assert boss.gold == 7 and coin not in room.objects_present
    mp.run("mpprendo mela sacco")
    assert apple in boss.inventory and not sack.contents
    mp.run("mpprendo tutto")
    assert sorted(o.vnum for o in boss.inventory) == [1, 3, 4]
    mp.run("mpimpugno clava")
    assert boss.equipped[P.WIELD] is club and club not in boss.inventory
    mp.run("mpposo tutto")
    assert boss.inventory == [] and sorted(o.vnum for o in room.objects_present) == [1, 3]
    boss.inventory.append(apple)
    mp.run("mpjunk mela")
    assert boss.inventory == []
    boss.inventory.append(sack)
    mp.run("mpscrap 1")  # anche per vnum
    assert boss.inventory == []


def test_mpaggressive_and_mpposition(mp: Any) -> None:
    from pachimud.character.enums import Position

    mp.boss.flags[:] = ["SENTINEL"]
    mp.run("mpaggressive self on")
    assert "AGGRESSIVE" in mp.boss.flags
    mp.run("mpaggressive self off")
    assert mp.boss.flags == ["SENTINEL"]
    mp.run("mpposition self 6")
    assert mp.boss.position == Position.SITTING
    mp.run("mpposition Capo 0", "mpposition Capo 12")  # fuori da 1-9: scartati
    assert mp.boss.position == Position.SITTING


def test_mpscast_is_silent_and_mpcast_is_not(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[bool] = []
    monkeypatch.setattr("pachimud.skill.casting.cast_for_trigger", lambda ch, spell, who, find, silent=False: calls.append(silent) or True)
    mp.run("mpcast 'sleep' self", "mpscast 'sleep' self")
    assert calls == [False, True]


def test_mpcommand_ignores_the_position(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.character.enums import Position

    seen: list[tuple[str, Position]] = []
    monkeypatch.setattr("pachimud.command.registry.execute_command", lambda m, name, *a: seen.append((name, m.position)))
    mp.boss.position = Position.SLEEPING
    mp.run("mpcommand say Ehi")
    assert seen == [("say", Position.STANDING)] and mp.boss.position == Position.SLEEPING  # eseguito in piedi, poi di nuovo a dormire


def test_block_command_is_collected(mp: Any) -> None:
    consumed: list[bool] = []
    trigger = Trigger(type="get", actions=["mpecho no", "block $n"])
    mp.world.rooms[1].triggers = [trigger]
    engine.new_pulse()
    engine.fire(mp.world.rooms[1], "get", mp.hero, room=mp.world.rooms[1], consumed=consumed)
    assert consumed == [True]


def test_f104_mp_syntax_and_validation() -> None:
    from pathlib import Path

    from pachimud.content import triggercheck, validate
    from pachimud.trigger import mpcommands

    for line in ("mpopen 1 2 3", "mpclose 1 2", "mpcommand say ciao", "mpjunk mela", "mpscrap mela", "mpprendo mela sacco", "mpposo tutto",
                 "mpimpugno clava", "mpaggressive self on", "mpposition self 6", "mpscast 'sleep' $n", "block $n", "mpasound Boom"):
        name, *args = line.split()
        if name not in mpcommands.USAGE:
            continue
        assert mpcommands.parse(name, list(args))[0] is None, line
    for line in ("mpopen 1 2 9", "mpopen 1 2", "mpclose 1", "mpcommand mpkill x", "mpjunk", "mpprendo", "mpaggressive self forse", "mpposition self 0", "block"):
        name, *args = line.split()
        assert mpcommands.parse(name, list(args))[0] is not None, line

    def check(kind: str, *actions: str) -> list[str]:
        report = validate.Report()
        triggercheck.check_actions(report, "x", kind, list(actions), Path("f.yaml"), lambda *k: 1, ("triggers", 0, "actions"), {}, {}, {"room": {}, "mob": {}, "object": {}})  # type: ignore[arg-type]
        return [i.code for i in report.errors]

    assert check("object", "mpopen 1 2 1", "mpclose 1 2", "mpaggressive Capo off", "mpposition Capo 6", "block $n", "mpechozone x", "mpasound x") == \
        ["trigger-room-missing"] * 4
    assert check("room", "mpjunk x", "mpprendo x", "mpposo x", "mpimpugno x", "mpscast 'x'", "mpcommand say x") == ["trigger-command-unknown"] * 6
    assert check("mob", "mpcommand nonesiste") == ["trigger-command-unknown"]


# --- F10.4 gruppo 4: funzioni di verifica ---


def _ok(mp: Any, cond: dict[str, Any], *, actor: Any = None, item: Any = None, **kw: Any) -> bool:
    ctx = engine.Ctx(mp.boss, actor or mp.hero, "", item, mp.world.rooms[1], mp.world.srv, **kw)
    return engine.check(Condition.model_validate(cond), ctx)


def test_f104_existence_and_counts(mp: Any) -> None:
    w = mp.world
    other = make_mob(w, 1, name="Gemello", vnum=50)
    far = make_mob(w, 3, name="Lontano", vnum=50)
    w.srv.mob_manager.mobs = {1: other, 2: far, 3: mp.boss}
    mp.boss.vnum = 51
    ball = NS(vnum=60, keywords="palla", short_description="una palla", contents=[], proto=NS(object_type="ARMOR", scripts=[]))
    mp.objs.append(ball)
    w.rooms[1].objects_present.append(ball)
    mp.hero.inventory, mp.hero.equipped = [NS(vnum=60, keywords="x", proto=NS(object_type="WEAPON"))], {}
    w.srv.zone_manager._objects_in_world = lambda: iter(mp.objs)
    assert _ok(mp, {"mobexists": {50: "== 2", 51: "1"}}) and not _ok(mp, {"mobexists": {50: "> 2"}})
    assert _ok(mp, {"mobinroom": {50: "== 1"}}) and not _ok(mp, {"mobinroom": {52: "> 0"}})
    assert _ok(mp, {"objexists": {60: ">= 1"}}) and not _ok(mp, {"objexists": {61: "> 0"}})
    assert _ok(mp, {"ovnumroom": {60: "== 1"}, "ovnumhere": {60: "== 2"}})  # a terra, e a terra + portata
    assert _ok(mp, {"otypehere": {"armatura": "1", "WEAPON": "1", "4": "0"}}) and not _ok(mp, {"otypehere": {"arma": "0"}})
    assert _ok(mp, {"pcinroom": 1, "pcinzone": ">= 1"}) and not _ok(mp, {"pcinroom": "> 1"})


def test_f104_character_characteristics(mp: Any) -> None:
    hero = mp.hero
    hero.strength, hero.dexterity = 16, 12
    hero.mana_current, hero.mana_max, hero.move_current, hero.move_max, hero.bank_gold = 5, 20, 10, 10, 300
    hero.class_levels = {"thief": 4, "warrior": 2}
    assert _ok(mp, {"stat": {"str": "> 15", "dex": "< 13"}}) and not _ok(mp, {"stat": {"cha": "> 0"}})
    assert _ok(mp, {"manaprcnt": "== 25", "moveprcnt": 100, "goldbank": ">= 300"})
    assert _ok(mp, {"numclass": 2, "hasmonoclass": 3}) and _ok(mp, {"hasmonoclass": "warrior"}) and not _ok(mp, {"hasmonoclass": 0})
    assert _ok(mp, {"numclass": 1, "who": "i"}) and not _ok(mp, {"goldbank": "> 0", "who": "i"})  # un mob ha una classe e non ha banca
    assert _ok(mp, {"age": ">= 0"}) and not _ok(mp, {"age": ">= 0", "who": "i"})  # un mob non ha eta'


def test_f104_properties_and_groups(mp: Any) -> None:
    hero, boss = mp.hero, mp.boss
    friend = make_player(mp.world, 1, name="Amico")
    hero.grouped, friend.grouped, friend.following = True, True, hero
    hero.followers.append(friend)
    assert _ok(mp, {"isgroupnumber": 2}) and _ok(mp, {"isgroupnumber": 1, "who": "i"})
    assert _ok(mp, {"isfollow": True}, actor=friend) and _ok(mp, {"isfollow": False}) and _ok(mp, {"isfollow": False}, actor=friend) is False
    assert _ok(mp, {"ischarmed": False, "isflying": False, "ismounted": False})
    hero.affects["FLYING"] = hero.affects["CHARM"] = 10
    assert _ok(mp, {"ischarmed": True, "isflying": True})
    from pachimud.character.enums import Position

    hero.position = Position.MOUNTED
    assert _ok(mp, {"ismounted": True})
    from pachimud.character.race.enums import ResistanceFlags

    boss.immunity, boss.resistance, boss.vulnerability = ResistanceFlags.FIRE, ResistanceFlags.COLD | ResistanceFlags.SLASH, ResistanceFlags.ACID
    boss.weapon_immunity = 2
    on_boss = {"who": "i"}
    assert _ok(mp, {"isimmune": "FUOCO", **on_boss}) and _ok(mp, {"isresistant": "freddo", **on_boss}) and _ok(mp, {"isresistant": "ARMI DA TAGLIO", **on_boss})
    assert _ok(mp, {"issusceptible": "ACIDO", **on_boss}) and _ok(mp, {"isimmune": "+2", **on_boss}) and not _ok(mp, {"isimmune": "NON_MAGICO", **on_boss})
    assert not _ok(mp, {"isimmune": "FREDDO", **on_boss}) and not _ok(mp, {"isresistant": "boh", **on_boss})
    assert not _ok(mp, {"isimmune": "BLOCCO", **on_boss}) and not _ok(mp, {"isresistant": "BLOCCO", **on_boss})


def test_f104_combat_functions(mp: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.fight import combat

    monkeypatch.setattr(combat, "hit_or_miss", lambda ch, victim, hitroll=0: ch is mp.hero)
    assert not _ok(mp, {"hashit": True})  # nessun avversario
    assert _ok(mp, {"hashit": True}, victim=mp.boss) and _ok(mp, {"hashit": False, "who": "i"}, victim=mp.hero)
    ring = NS(vnum=1)
    assert _ok(mp, {"washit": True}, kind="fightwashit", holder=mp.hero, item=ring) and _ok(mp, {"washit": False}, item=ring)
    monkeypatch.setattr("pachimud.character.saving.saves_spell", lambda who, kind: who is mp.boss and kind == "spell")
    assert _ok(mp, {"ifsaves": True, "who": "i"}) and _ok(mp, {"ifsaves": False})


def test_f104_object_functions(mp: Any) -> None:
    from pachimud.object.enums import ObjectWearPosition as P

    sword = NS(vnum=70, keywords="spada", proto=NS(object_type="WEAPON"))
    lamp = NS(vnum=71, keywords="lampada", proto=NS(object_type="LIGHT"))
    shield = NS(vnum=72, keywords="scudo", proto=NS(object_type="ARMOR"))
    mp.hero.inventory, mp.hero.equipped = [lamp, NS(vnum=70, keywords="spada", proto=NS(object_type="WEAPON"))], {P.WIELD: sword, P.SHIELD: shield}
    assert _ok(mp, {"ovnuminv": {70: "1", 71: "1"}, "ovnumwear": {70: "1", 72: "1", 71: "0"}, "ovnumcarry": {70: "2"}})
    assert _ok(mp, {"isholding": 70, "iswearing": 72}) and not _ok(mp, {"isholding": 72}) and not _ok(mp, {"iswearing": 99})
    assert _ok(mp, {"ovnum": 70, "objtype": "arma"}, item=sword) and _ok(mp, {"objtype": 5}, item=sword) and _ok(mp, {"objtype": ">= 5"}, item=sword)
    assert not _ok(mp, {"objtype": "armatura"}, item=sword) and not _ok(mp, {"ovnum": 70})  # senza oggetto: falso


def test_f104_time_functions(mp: Any) -> None:
    mp.world.srv.weather = NS(sky=2, day=10, month=3)
    assert _ok(mp, {"isweather": 2, "isday": "> 9", "ismonth": "<= 3"}) and not _ok(mp, {"isweather": 0})
    mp.world.srv.weather = None
    assert not _ok(mp, {"isweather": 0})


def test_f104_conditions_are_validated() -> None:
    from pathlib import Path

    from pachimud.content import triggercheck, validate

    def errors(cond: dict[str, Any]) -> list[str]:
        report = validate.Report()
        block = IfBlock.model_validate({"if": cond, "then": ["mpecho x"]})
        forms: dict[str, dict[int, Any]] = {"room": {}, "mob": {50: 1}, "object": {60: 1}}
        triggercheck.check_actions(report, "x", "mob", [block], Path("f.yaml"), lambda *k: 1, ("t", 0), {}, {"thief": 1}, forms)  # type: ignore[arg-type]
        return [i.code for i in report.issues]

    assert errors({"mobexists": {50: "> 0"}, "ovnumhere": {60: "1"}, "otypehere": {"arma": "2"}, "stat": {"str": ">= 10"}, "isimmune": "FUOCO",
                   "isresistant": "ARMI_DA_TAGLIO", "hasmonoclass": "thief", "objtype": "WEAPON", "pcinzone": "> 2", "isday": 3, "isholding": 4}) == []
    assert errors({"isimmune": "BLOCCO"}) == [] and errors({"isresistant": "BLOCCO"}) == ["trigger-condition-invalid"]
    assert errors({"mobexists": {99: "> 0"}}) == ["trigger-mob-missing"] and errors({"ovnuminv": {99: "> 0"}}) == ["trigger-object-missing"]
    assert errors({"mobexists": {"x": "> 0"}, "otypehere": {"boh": "1"}, "ovnumwear": {60: "mah"}}) == ["trigger-condition-invalid"] * 3
    assert errors({"age": "tanto", "isweather": "x", "objtype": "boh", "isresistant": "boh", "isimmune": "+9", "isholding": "spada", "stat": {"str": "forte"}}) \
        == ["trigger-condition-invalid"] * 7
    assert errors({"hasmonoclass": "nessuna"}) == ["class-unknown"]
    with pytest.raises(ValidationError):
        Condition.model_validate({"stat": {"luck": "> 1"}})


# --- F10.4 gruppo 5: annidamento ---


def test_if_nesting_limit_is_25_and_runs_safely(mp: Any) -> None:
    from pachimud.trigger.schema import MAX_IF_DEPTH

    assert MAX_IF_DEPTH == 25
    actions: list[Any] = ["say Fondo"]
    for _ in range(MAX_IF_DEPTH):
        actions = [{"if": {"chance": 100}, "then": actions}]
    mp.boss.triggers[:] = [Trigger(type="speech", actions=actions)]
    engine.new_pulse()
    assert engine.fire(mp.boss, "speech", mp.hero, "x") and mp.cmds == [("Capo", "say", "Fondo")]
    with pytest.raises(ValidationError):
        Trigger(type="speech", actions=[{"if": {"chance": 100}, "then": actions}])  # 26 livelli  # type: ignore[arg-type]


def test_d11_budget_is_per_owner_and_event(done: list[tuple[str, ...]]) -> None:
    """Un NPC che ha esaurito le azioni non toglie nulla agli altri ne' ai suoi eventi di un altro tipo."""
    cfg = TriggersConfig(max_actions_per_pulse=3)
    chatty = FakeMob(trig(actions=["say a"] * 5), cfg=cfg)
    giver = FakeMob(Trigger(type="give", actions=["say grazie"]), cfg=cfg)
    engine.fire(chatty, "speech", None, "x")  # type: ignore[arg-type]
    assert len(done) == 3
    assert engine.fire(giver, "give", NS(name="Luca"), "", None) and len(done) == 4  # type: ignore[arg-type]


def test_condition_race_fighting_effect_vnum_name(mp: Any) -> None:
    """Le verifiche su chi che altri test non toccano: razza, combattimento, effetto, vnum del mob, nome."""
    ctx = engine.Ctx(mp.boss, mp.hero, "", None, mp.world.rooms[1], mp.world.srv)

    def ok(**kw: Any) -> bool:
        return engine.check(Condition(**kw), ctx)

    assert ok(race=(mp.hero.race_id or "").upper()) and not ok(race="nessuna")
    assert ok(is_fighting=False) and not ok(is_fighting=True)
    assert ok(has_effect="sleep") is False
    assert not ok(vnum=1) and not ok(vnum=">= 0")  # chi ha causato l'evento e' un giocatore
    assert ok(name=mp.hero.name) and not ok(name="zzz")
