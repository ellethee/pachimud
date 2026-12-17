"""Le `spec_proc` implementate (`velenoso`, `guardia_cittadina`) e gli alias `soffio_*`."""

from fakes import NS
from types import SimpleNamespace
from typing import Any

import pytest

from test_mob_alive import make_room, mob, player

from pachimud.trigger import engine
from pachimud.trigger.schema import Trigger
from pachimud.mob.mob import Mob
from pachimud.mob.schema.loader_mob import LoaderMob
from pachimud.spec import registry
from pachimud.spec.catalog import catalog, mob_triggers, status


def catalog_triggers(name: str) -> list[Trigger]:
    """I trigger che il catalogo da' a un mob con `spec: name`."""
    return mob_triggers(SimpleNamespace(triggers=[], spec=name))


def test_a_spec_breath_alias_gives_the_mob_its_breath() -> None:
    base: dict[str, Any] = dict(vnum=1, keywords="k", short_description="s", long_description="l", detailed_description="d", level=5, thac0=20,
                                armor_class=5, hp_dice="1d8+1", damage_dice="1d4+0")
    assert Mob.from_proto(LoaderMob(**base, spec="soffio_gelido")).breath == ["frost"]
    assert Mob.from_proto(LoaderMob(**base, spec="soffio_gelido", breath=["fire"])).breath == ["fire"]
    assert Mob.from_proto(LoaderMob(**base)).breath == [] and Mob.from_proto(LoaderMob(**base, spec="velenoso")).spec == "velenoso"
    assert all(status("mob", n) == "alias" for n in ("soffio_acido", "soffio_gassoso", "soffio_elettrico", "soffio_gelido", "soffio_infuocato"))


BASE: dict[str, Any] = dict(vnum=1, keywords="k", short_description="s", long_description="l", detailed_description="d", level=5, thac0=20,
                            armor_class=5, hp_dice="1d8+1", damage_dice="1d4+0")


def test_the_core_specs_are_made_of_triggers() -> None:
    assert {n for n, i in catalog("mob").items() if i.status == "implemented"} == {"velenoso", "guardia_cittadina"}
    assert not registry.names("mob") & {"velenoso", "guardia_cittadina", "stalliere"}
    assert status("mob", "stalliere") == "alias"
    own = {"type": "fight", "actions": ["emote sibila"]}
    snake = Mob.from_proto(LoaderMob.model_validate({**BASE, "spec": "velenoso", "triggers": [own]}))
    assert [(t.type, t.from_spec) for t in snake.triggers] == [("fight", False), ("fight", True)]
    assert [t.type for t in Mob.from_proto(LoaderMob(**BASE, spec="guardia_cittadina")).triggers] == ["random"]


def _world(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, list[str], list[tuple[Any, ...]]]:
    """Una stanza, le azioni `mpscast` e `mpkill` registrate invece che eseguite e `can_see` sempre vero."""
    rooms = {1: make_room(1)}
    casts: list[str] = []
    cmds: list[tuple[Any, ...]] = []
    monkeypatch.setattr("pachimud.zone.room.room.can_see", lambda a, b: True)
    monkeypatch.setattr("pachimud.skill.casting.cast_for_trigger", lambda ch, name, *a, **k: casts.append(name))
    monkeypatch.setattr("pachimud.command.registry.execute_command", lambda m, *a: cmds.append(a))
    engine.new_pulse()
    return NS(rooms=rooms, srv=NS(room=lambda v: rooms[v], mobs={}, pcs={}, linkdead={})), casts, cmds


def test_the_city_guard_attacks_a_killer_and_leaves_others_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    w, _casts, cmds = _world(monkeypatch)
    guard = mob(w, triggers=catalog_triggers("guardia_cittadina"))
    someone = player(w, name="Tizio", is_player_killer=False)
    engine.fire(guard, "random")
    assert not cmds and "spec.guardia_cittadina.room" not in w.rooms[1].said
    someone.is_player_killer = True
    engine.fire(guard, "random")
    assert cmds == [("attack", "Tizio")] and "spec.guardia_cittadina.room" in w.rooms[1].said


@pytest.mark.parametrize(("roll", "bites"), [(50, True), (51, False)])
def test_the_poisonous_mob_bites_and_poisons_half_the_rounds(monkeypatch: pytest.MonkeyPatch, roll: int, bites: bool) -> None:
    w, casts, _cmds = _world(monkeypatch)
    monkeypatch.setattr(engine, "randint", lambda a, b: roll)
    snake = mob(w, triggers=catalog_triggers("velenoso"))
    victim = player(w)
    snake.fighting = victim
    engine.fire(snake, "fight", victim)
    assert casts == (["poison"] if bites else []) and ("spec.velenoso.room" in w.rooms[1].said) is bites


def test_a_spec_fight_trigger_fires_besides_the_mob_own_one(monkeypatch: pytest.MonkeyPatch) -> None:
    """Di `fight` scatta solo il primo trigger: quelli della spec contano a parte."""
    w, casts, cmds = _world(monkeypatch)
    monkeypatch.setattr(engine, "randint", lambda a, b: 1)
    own = [Trigger.model_validate({"type": "fight", "actions": [f"emote {word}"]}) for word in ("sibila", "soffia")]
    snake = mob(w, triggers=[*own, *catalog_triggers("velenoso")])
    victim = player(w)
    snake.fighting = victim
    engine.fire(snake, "fight", victim)
    assert cmds == [("emote", "sibila")] and casts == ["poison"]
