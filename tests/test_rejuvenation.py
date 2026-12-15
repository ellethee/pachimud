"""Ringiovanimento: effetto `rejuvenate`, eta' mostrata e obiettivo `peter_pan`."""

from typing import Any

from pachimud import objectives
from pachimud.character.body import SECS_PER_YEAR, START_AGE, age_years
from pachimud.character.character import Character
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.skill.effects import run_effects
from pachimud.skill.schema.loader_skill import LoaderSkill


def test_ringiovanisce_ma_non_sotto_l_eta_iniziale(fake_world: Any, monkeypatch: Any) -> None:
    """Toglie 5 anni, poi si ferma a `START_AGE`; l'obiettivo scatta una volta."""
    world, room, _ = fake_world
    ch = Character(srv=world, name="Alfa", played_seconds=8 * SECS_PER_YEAR)  # type: ignore[arg-type]
    ch.room = room
    seen: list[str] = []
    monkeypatch.setattr(objectives, "add", lambda c, counter, n=1: seen.append(counter))
    spell = LoaderSkill.model_validate(load_yaml(PACKAGED_DEFINITIONS / "skills" / "rejuvenate.yaml", dict))
    assert age_years(ch.age_played) == START_AGE + 8
    run_effects(spell, ch, ch, 40)
    assert age_years(ch.age_played) == START_AGE + 3 and seen == ["rejuvenated"]
    run_effects(spell, ch, ch, 40)
    run_effects(spell, ch, ch, 40)
    assert age_years(ch.age_played) == START_AGE and ch.rejuvenated_seconds <= ch.played
