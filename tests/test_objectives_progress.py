"""Contatori degli obiettivi di profilo agganciati alle azioni: accesso, pratica, adepto senza morire, rune, teletrasporto, identificazione."""

import asyncio
from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud.character import leveling
from pachimud.command import skills as skills_cmd
from pachimud.extras.runes import service as runes
from pachimud.objectives import service as svc
from pachimud.server import player as player_mod
from pachimud.skill import object_spells, travel
from test_objectives import _pg


def _counters(ch: Any) -> dict[str, int]:
    return svc.data(ch.player.account)["counters"]


@pytest.fixture(autouse=True)
def _clean() -> None:
    svc.DIRTY.clear()


def test_login_counts_one_day_once(monkeypatch: pytest.MonkeyPatch) -> None:
    ch, _ = _pg()

    async def nothing(*_: Any, **__: Any) -> Any:
        return None

    monkeypatch.setattr(player_mod.boards, "store", lambda s: NS(ensure_loaded=nothing))
    monkeypatch.setattr(player_mod.mail, "has_mail", nothing)
    import pachimud.weather.events as events

    monkeypatch.setattr(events, "emit_async", nothing)
    fake = NS(server=None, character=ch)
    for _ in range(2):
        asyncio.run(player_mod.Player._on_enter(fake))  # type: ignore[arg-type]
    assert _counters(ch)["login_days"] == 1


def test_mastering_a_skill_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    ch, _ = _pg()
    skill = NS(skill_id="bash", max_learn=60, levels={"w": 1}, name="bash", title=lambda lang: "bash")
    ch.srv.skill_manager = NS(find=lambda w: skill)  # type: ignore[union-attr]
    ch.practices, ch.class_levels, ch.intelligence = 2, {"w": 5}, 10
    ch.srv.ability_tables = NS(learn_bonus=lambda i: 100)  # type: ignore[union-attr]
    monkeypatch.setattr(skills_cmd, "is_immortal", lambda c: False)
    monkeypatch.setattr(skills_cmd, "guildmaster_in_room", lambda c: [NS()])
    monkeypatch.setattr(skills_cmd, "lore_skills_in_room", lambda c: set())
    monkeypatch.setattr(skills_cmd, "_teachable", lambda *a: True)
    skills_cmd.practice_cmd(ch, "bash")
    assert _counters(ch)["mastered_skills"] == 1


@pytest.mark.parametrize("died, expected", [(False, 1), (True, None)])
def test_adept_without_dying(monkeypatch: pytest.MonkeyPatch, died: bool, expected: int | None) -> None:
    ch, _ = _pg()
    ch.class_levels, ch.experience = {"w": 40}, 10
    if died:
        ch.trigger_vars["deaths"] = "1"
    monkeypatch.setattr(leveling, "exp_for", lambda *a: 1)
    monkeypatch.setattr(leveling, "race_max", lambda *a: 50)
    monkeypatch.setattr(leveling, "advance_level", lambda *a: None)
    monkeypatch.setattr(leveling, "set_title", lambda *a: None)
    monkeypatch.setattr(leveling, "max_level", lambda c: 41)
    assert leveling.gain_level(ch, "w")
    assert _counters(ch).get("adept_survivors") == expected


def test_runing_an_object_counts() -> None:
    ch, _ = _pg("Ann")
    ring = NS(has_extra=lambda f: False, proto=NS(rarity="common", clan_id=None), is_runed=False, is_reforged=False, state={})
    assert runes.rune_object(ring, ch) is None  # type: ignore[arg-type]
    assert _counters(ch)["runed_objects"] == 1


def test_teleport_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    ch, _ = _pg()
    ch.room.echo = lambda *a, **k: None  # type: ignore[attr-defined]
    ch.srv.rooms = {2: NS(vnum=2, flags=[], is_void=False)}  # type: ignore[union-attr]
    monkeypatch.setattr(type(ch), "move_to_room", lambda self, v: None)
    travel.teleport(NS(skill_id="teleport"), ch, ch, 10)  # type: ignore[arg-type]
    assert _counters(ch)["teleports"] == 1


def test_teleport_counts_for_the_caster_not_the_victim(monkeypatch: pytest.MonkeyPatch) -> None:
    caster, _ = _pg("Ann")
    victim, _ = _pg("Bob")
    caster.room.echo = victim.room.echo = lambda *a, **k: None  # type: ignore[attr-defined]
    victim.srv.rooms = {2: NS(vnum=2, flags=[], is_void=False)}  # type: ignore[union-attr]
    monkeypatch.setattr(type(victim), "move_to_room", lambda self, v: None)
    monkeypatch.setattr(travel, "saves_spell", lambda *a, **k: False)
    travel.teleport(NS(skill_id="teleport"), caster, victim, 10)  # type: ignore[arg-type]
    assert _counters(caster).get("teleports") == 1 and not _counters(victim).get("teleports")


def test_identifying_a_rare_object_counts_once_per_object() -> None:
    ch, _ = _pg()
    proto = NS(rarity="rare", vnum=7, object_type="TREASURE")
    obj = NS(has_extra=lambda f: False, proto=proto, state={}, keywords="gem", short_description="gem", extra_flags=[], weight=1, cost=1, affects={})
    skill = NS(skill_id="identify")
    for _ in range(2):
        object_spells.identify(skill, ch, obj, 10)  # type: ignore[arg-type]
    assert _counters(ch)["rarities_identified"] == 1
