"""Hook `handler` delle magie, effetti `restore`/`unless_affected`, silenzio e probabilita' di fallire (`spellfail`)."""

from types import SimpleNamespace as NS
from typing import Any

from pachimud.character.character import Character
from pachimud.skill import casting
from pachimud.skill.casting import cast, spell_fail_max
from pachimud.skill.effects import apply_affect, run_effects
from pachimud.skill.handlers import resolve_handler, spell_handler
from pachimud.skill.schema.loader_skill import LoaderSkill


def make(world: Any, room: Any, skill: dict[str, Any]) -> tuple[Character, LoaderSkill]:
    sk = LoaderSkill.model_validate({"skill_id": "t", "name": "t", "targets": ["CHAR_ROOM", "SELF_ONLY"], **skill})
    world.skill_manager = NS(skills={"t": sk}, affect_skill=lambda n: None)
    pg = Character(srv=world, name="Mago", class_levels={"mage": 10}, level=10, mana_current=100, mana_max=100,  # type: ignore[arg-type]
                   skill_percentages={"t": 100})
    pg.room = room
    return pg, sk


def test_handler_registrato_o_per_percorso_viene_eseguito(fake_world: Any) -> None:
    world, room, _ = fake_world
    seen: list[tuple[str, int]] = []

    @spell_handler("prova")
    def prova(skill: LoaderSkill, caster: Any, target: Any, level: int) -> None:
        seen.append((skill.skill_id, level))

    pg, sk = make(world, room, {"handler": "prova", "levels": {"mage": 1}})
    run_effects(sk, pg, pg, 7)
    assert seen == [("t", 7)]
    assert resolve_handler("pachimud.skill.handlers:resolve_handler") is resolve_handler
    assert resolve_handler("non.esiste:nulla") is None


def test_restore_e_unless_affected(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, sk = make(world, room, {"effects": [{"type": "restore", "stat": "move", "amount": 30}],
                                "messages": {"target": "ok", "already": "gia"}})
    pg.move_max, pg.move_current = 100, 50
    run_effects(sk, pg, pg, 5)
    assert pg.move_current == 80
    run_effects(sk, pg, pg, 5)
    run_effects(sk, pg, pg, 5)
    assert pg.move_current == 100  # non oltre il massimo
    sk2 = sk.model_copy(update={"effects": [{"type": "affect", "name": "AID", "duration": 10, "unless_affected": ["AID"]}]})
    said: list[str] = []
    pg.message = said.append  # type: ignore[method-assign]
    run_effects(sk2, pg, pg, 5)
    run_effects(sk2, pg, pg, 5)
    assert pg.affects["AID"] == 10 and said[-1] == "skill:t.already"


def test_silenzio_blocca_cast_e_say(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, sk = make(world, room, {"levels": {"mage": 1}, "mana": 5, "effects": [{"type": "restore", "stat": "mana", "amount": 1}]})
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    apply_affect(pg, "SILENCE", 5, {})
    cast(pg, ("t",))
    assert pg.mana_current == 100  # non e' partita
    pg.affects.pop("SILENCE")
    cast(pg, ("t",))
    assert pg.mana_current == 92  # costo 9, poi `restore` ne ridona 1
    assert spell_fail_max(pg, sk) == 101


def test_spellfail_dai_modificatori(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, sk = make(world, room, {"levels": {"mage": 1}})
    apply_affect(pg, "FEEBLEMIND", 24, {"spellfail": 70})
    assert spell_fail_max(pg, sk) == 171
