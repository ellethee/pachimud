"""`pose` (tabella delle pose), `reply`."""

from types import SimpleNamespace as NS
from typing import Any, cast

from pachimud.character.character import Character
from pachimud.command import poses, socials
from pachimud.config.paths import PACKAGED_DEFINITIONS


def _pg(world: Any, room: Any, **kw: Any) -> tuple[Character, list[str]]:
    said: list[str] = []
    world.cfg = NS(definition_roots=[PACKAGED_DEFINITIONS], default_language="en")
    c = Character(srv=world, name="Bo", strength=12, hit_points_current=10, hit_points_max=10, **kw,  # type: ignore[arg-type]
                  player=cast(Any, type("Pl", (), {"language": "en", "t": lambda s, k, **a: k, "send_message": said.append})()))
    c.room = room
    room.characters_present.append(c)
    return c, said


def test_poses_table_has_19_levels_with_four_classes() -> None:
    table = poses.load_poses([PACKAGED_DEFINITIONS])
    assert len(table) == 19 and table[0]["level"] == 5
    assert set(table[0]["messages"]["en"]) == {"mage", "cleric", "thief", "warrior"}
    assert table[0]["messages"]["en"]["thief"]["poser"] == "You perform a small cardtrick."


def test_pose_needs_a_posing_class_above_level_five(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, said = _pg(world, room, class_levels={"ranger": 30})
    poses.pose_cmd(c)
    assert said[-1] == "commands.misc.pose.errors.none"
    c2, said2 = _pg(world, room, class_levels={"mage": 12})
    poses.pose_cmd(c2)
    assert said2[-1] and "commands.misc" not in said2[-1] and "$" not in said2[-1]


def test_reply_answers_the_last_teller(monkeypatch: Any, fake_world: Any) -> None:
    world, room, _ = fake_world
    c, said = _pg(world, room)
    socials.reply(c)
    assert said[-1] == "commands.socials.reply.errors.nobody"
    calls: list[tuple] = []
    monkeypatch.setattr(socials, "tell", lambda ch, who, *msg: calls.append((who, msg)))
    c.last_teller = "Anselmo"
    socials.reply(c, "ciao", "a", "te")
    assert calls == [("Anselmo", ("ciao", "a", "te"))]
