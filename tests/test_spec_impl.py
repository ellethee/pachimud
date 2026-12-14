"""Le `spec_proc` implementate (`velenoso`, `guardia_cittadina`) e gli alias `soffio_*`."""

from types import SimpleNamespace as NS
from typing import Any

from test_mob_alive import make_room, mob, player

from pachimud import spec
from pachimud.mob.mob import Mob
from pachimud.mob.schema.loader_mob import LoaderMob
from pachimud.spec import registry
from pachimud.spec.catalog import catalog, status


def test_a_spec_breath_alias_gives_the_mob_its_breath() -> None:
    base: dict[str, Any] = dict(vnum=1, keywords="k", short_description="s", long_description="l", detailed_description="d", level=5, thac0=20,
                                armor_class=5, hp_dice="1d8+1", damage_dice="1d4+0")
    assert Mob.from_proto(LoaderMob(**base, spec="soffio_gelido")).breath == ["frost"]
    assert Mob.from_proto(LoaderMob(**base, spec="soffio_gelido", breath=["fire"])).breath == ["fire"]
    assert Mob.from_proto(LoaderMob(**base)).breath == [] and Mob.from_proto(LoaderMob(**base, spec="velenoso")).spec == "velenoso"
    assert all(status("mob", n) == "alias" for n in ("soffio_acido", "soffio_gassoso", "soffio_elettrico", "soffio_gelido", "soffio_infuocato"))


def test_the_implemented_specs_are_registered() -> None:
    assert {n for n, i in catalog("mob").items() if i.status == "implemented"} == {"velenoso", "guardia_cittadina", "stalliere"}
    assert all(registry.handler("mob", n) for n in ("velenoso", "guardia_cittadina"))


def _world(**srv: Any) -> Any:
    rooms = {1: make_room(1)}
    return NS(rooms=rooms, srv=NS(room=lambda v: rooms[v], mobs={}, pcs={}, linkdead={}, **srv))


def test_the_city_guard_attacks_a_killer_and_leaves_others_alone(monkeypatch: Any) -> None:
    hits: list[Any] = []
    monkeypatch.setattr("pachimud.fight.combat.hit", lambda ch, victim, *a, **k: hits.append((ch, victim)))
    monkeypatch.setattr("pachimud.zone.room.room.can_see", lambda a, b: True)
    w = _world()
    room = w.rooms[1]
    guard, honest, killer = mob(w, spec="guardia_cittadina"), player(w, name="Onesto"), player(w, name="Assassino", is_player_killer=True)
    assert spec.run("mob", guard, "fight") is False and not hits
    room.characters_present.remove(killer)  # `player` mette ognuno nella stanza
    assert spec.run("mob", guard, "pulse") is False and not hits
    room.characters_present.append(killer)
    assert spec.run("mob", guard, "pulse") is True and hits == [(guard, killer)] and "spec.guardia_cittadina.room" in room.said


def test_the_poisonous_mob_bites_and_poisons_while_fighting(monkeypatch: Any) -> None:
    calls: list[Any] = []
    monkeypatch.setattr("pachimud.skill.effects.run_effects", lambda skill, caster, target, level: calls.append((skill, caster, target, level)))
    skill = object()
    w = _world(skill_manager=NS(skills={"poison": skill}))
    snake, victim = mob(w, spec="velenoso"), player(w)
    assert spec.run("mob", snake, "fight") is False  # non combatte
    snake.fighting = victim
    assert spec.run("mob", snake, "pulse") is False and not calls
    assert spec.run("mob", snake, "fight") is True and calls == [(skill, snake, victim, snake.level)]
    assert "spec.velenoso.room" in w.rooms[1].said
