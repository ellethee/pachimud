"""`swim`, `sign` e `carve`."""

from typing import Any, cast

import pytest

from fakes import NS, stock_skills

from pachimud.character.character import Character
from pachimud.command.field_skills import SWIM_TIRED, carve_cmd, sign_cmd, swim_cmd
from pachimud.object.object import make_corpse_object
from pachimud.object.schema.loader_object import FoodProto



def base(**kw: Any) -> dict[str, Any]:
    return dict(keywords=kw.pop("keywords", "x"), short_description=kw.pop("short", "un oggetto"), long_description="l", **kw)


def pg(world: Any, room: Any, **kw: Any) -> tuple[Character, list[str]]:
    said: list[str] = []
    c = Character(srv=world, name="Bo", strength=12, hit_points_current=10, hit_points_max=10, **kw,
                  player=cast(Any, type("Pl", (), {"language": "en", "t": lambda s, k, **a: k, "send_message": said.append})()))
    c.room = room
    return c, said


def test_swim_gives_water_breath_then_exhausts(fake_world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pachimud.command.field_skills.randint", lambda a, b: a)  # tiro 1..101: 101 fallirebbe anche al 100%
    world, room, _ = fake_world
    c, said = pg(world, room, skill_percentages={"swim": 100})
    c.move_max = 100
    swim_cmd(c)
    assert c.affects["WATER_BREATH"] == 11 and SWIM_TIRED in c.affects and c.move_max == 90
    swim_cmd(c)
    assert said[-1] == "skill:swim.player.try"  # respiri gia' sott'acqua: `AFF_WATERBREATH` esce in silenzio, anche se sei esausto
    del c.affects["WATER_BREATH"]
    swim_cmd(c)
    assert said[-1] == "skill:swim.errors.tired"


def test_swim_without_skill_is_afraid(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, said = pg(world, room, skill_percentages={"swim": 0})
    swim_cmd(c)
    assert "WATER_BREATH" not in c.affects and "skill:swim.player.afraid" in said


def test_sign_is_understood_only_with_the_skill(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, said_a = pg(world, room, skill_percentages={"sign": 100})
    b, said_b = pg(world, room, skill_percentages={"sign": 100})
    c, said_c = pg(world, room, skill_percentages={})
    room.characters_present.extend([a, b, c])
    a.room = b.room = c.room = room
    for who in (a, b, c):
        who.is_mob = False
    sign_cmd(a)
    assert said_a[-1] == "skill:sign.errors.what"
    sign_cmd(a, "ciao", "a", "tutti")
    assert said_a[-1] == "skill:sign.player.said"
    assert said_b[-1] == "skill:sign.room.message" and said_c[-1] == "skill:sign.room.funny"


def test_sign_difficulty_uses_the_words_written(fake_world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """`sign`: la difficolta' per chi guarda e' la lunghezza della prima parola scritta meno il numero di parole (contate sul testo
    originale), non quella della parola a caso che esce quando il segno non riesce."""
    monkeypatch.setattr("pachimud.command.field_skills.randint", lambda a, b: b)  # il tiro piu' alto: conta solo la difficolta'
    monkeypatch.setattr("pachimud.command.field_skills._garble", lambda text, learned: "acetacitacilicio x y")
    world, room, _ = fake_world
    a, _said_a = pg(world, room, skill_percentages={"sign": 5})
    b, said_b = pg(world, room, skill_percentages={"sign": 5})
    room.characters_present.extend([a, b])
    sign_cmd(a, "ab", "cd", "ef")  # 2 - 3 parole: difficolta' 1, la capisce
    assert said_b[-1] == "skill:sign.room.message"


def test_sign_negative_difficulty_rolls_over_a_range_as_wide_as_it(fake_world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Tiro 1..diff con `diff` negativo: il resto della divisione ha il segno del dividendo, quindi il tiro e' in 1..|diff|
    (non sempre 1): con molte parole corte chi guarda con poca abilita' non capisce quasi mai."""
    monkeypatch.setattr("pachimud.command.field_skills.randint", lambda a, b: b)  # il tiro piu' alto possibile
    monkeypatch.setattr("pachimud.command.field_skills._garble", lambda text, learned: "x y z")
    world, room, _ = fake_world
    a, _said_a = pg(world, room, skill_percentages={"sign": 5})
    b, said_b = pg(world, room, skill_percentages={"sign": 5})
    room.characters_present.extend([a, b])
    sign_cmd(a, *"a b c d e f g h".split())  # 1 meno 8 parole: difficolta' negativa (7 in valore assoluto), tiro in 1..7 contro 5
    assert said_b[-1] == "skill:sign.room.funny"


def test_carve_makes_a_ration_and_wears_the_corpse(fake_world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pachimud.command.field_skills.randint", lambda a, b: a)  # senza il tiro che con 100% falliva una volta su 101
    world, room, _ = fake_world
    c, said = pg(world, room, skill_percentages={"ration": 100}, class_levels={"ranger": 5}, mana_current=50)
    corpse = make_corpse_object("un lupo", "lupo", 10)
    room.objects_present.append(corpse)
    food = type("Mgr", (), {"get_new_instance": lambda s, vnum: __import__("pachimud.object.object", fromlist=["Object"]).Object(
        FoodProto(vnum=vnum, object_type="FOOD", hours=12, **base(keywords="bacche")))})()
    world.object_manager = food
    world.skill_manager = NS(skills={**stock_skills(), "find_food": NS(creates=21)})
    carve_cmd(c, "cadavere")
    rations = [o for o in room.objects_present if o is not corpse]
    assert len(rations) == 1 and rations[0].short_description == "skill:ration.object.short"
    assert corpse.overrides["weight"] == 50
    carve_cmd(c, "cadavere")  # peso 50: niente buona carne
    assert said[-1] == "skill:ration.errors.no_meat"
