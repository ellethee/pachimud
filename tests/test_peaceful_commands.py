"""`check_peaceful`: in una stanza PEACEFUL `backstab`, `rescue`, `assist` e `breath` rifiutano subito."""

from typing import Any

import pytest

from pachimud.character.character import Character
from pachimud.command.fight_skills import assist_cmd, backstab_cmd, rescue_cmd
from pachimud.command.shapes import breath_cmd
from pachimud.mob.mob import Mob


def _scene(world: Any, room: Any, classes: dict[str, int]) -> tuple[Character, Mob, list[str]]:
    """Un personaggio e un orco nella stanza PEACEFUL; ritorna anche i messaggi che il personaggio riceve."""
    room.flags = ["PEACEFUL"]
    ch = Character(srv=world, name="Alfa", class_levels=classes, level=20, hit_points_current=100, hit_points_max=100,  # type: ignore[arg-type]
                   skill_percentages={"backstab": 100, "rescue": 100})
    orc = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=50, hit_points_max=50, level=10)
    ch.room = orc.room = room
    said: list[str] = []
    ch.message = said.append  # type: ignore[method-assign]
    return ch, orc, said


@pytest.mark.parametrize(("command", "classes", "key"), [
    (backstab_cmd, {"thief": 20}, "fight.skill.peaceful"),
    (rescue_cmd, {"warrior": 20}, "skill:rescue.errors.peaceful"),
    (assist_cmd, {"mage": 20}, "commands.fight.assist.errors.peaceful"),
])
def test_abilita_di_combattimento_rifiutano_in_stanza_pacifica(fake_world: Any, command: Any, classes: dict[str, int], key: str) -> None:
    """Il rifiuto e' il primo controllo, prima del bersaglio e della classe (anche con un bersaglio qualunque)."""
    world, room, _ = fake_world
    ch, orc, said = _scene(world, room, classes)
    command(ch, "orco")
    assert said == [ch.t(key)] and ch.fighting is None and orc.fighting is None


def test_breath_rifiuta_in_stanza_pacifica_col_suo_testo(fake_world: Any) -> None:
    """`breath`: "That wouldn't be nice at all."."""
    world, room, _ = fake_world
    ch, orc, said = _scene(world, room, {"mage": 20})
    breath_cmd(ch, "orco")
    assert said == [ch.t("fight.breath.peaceful")]
