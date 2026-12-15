"""Impostazioni (`imposto`): toggle autouscite, autodivisione, noconvoca, noseguimi, novelocita, noavvisizona e fuga."""

from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

from pachimud.character import preferences as settings
from pachimud.command import misc, movement
from pachimud.fight.combat import _wimpy

from test_misc_commands import keys, person, world


def test_defaults_and_toggles_survive_in_the_preferences_list() -> None:
    ch: Any = NS(preferences=[])
    assert settings.is_on(ch, "autouscite") and settings.is_on(ch, "autodivisione")  # default SI
    assert not any(settings.is_on(ch, n) for n in ("noconvoca", "noseguimi", "novelocita", "noavvisizona"))  # default NO
    settings.set_on(ch, "autouscite", False)
    settings.set_on(ch, "noseguimi", True)
    assert ch.preferences == ["noautoexits", "nofollow"]
    assert not settings.is_on(ch, "autouscite") and settings.is_on(ch, "noseguimi")
    settings.set_on(ch, "autouscite", True)
    settings.set_on(ch, "noseguimi", False)
    assert ch.preferences == []


def test_flee_percent_triggers_below_the_threshold() -> None:
    ch: Any = NS(preferences=[], hit_points_current=30, hit_points_max=100, is_mob=False)
    assert settings.flee_percent(ch) == 0 and not _wimpy(ch)
    settings.set_flee_percent(ch, 40)
    assert settings.flee_percent(ch) == 40 and _wimpy(ch)
    ch.hit_points_current = 40
    assert not _wimpy(ch)  # esattamente al 40%: non ancora
    settings.set_flee_percent(ch, 0)
    ch.hit_points_current = 1
    assert not _wimpy(ch) and ch.preferences == []


def test_set_command_toggles_and_flee(fake_world: Any, tmp_path: Path) -> None:
    w, room = world(fake_world, tmp_path)
    a, said = person(room, "Alfa", w)
    misc.set_cmd(a, "noconvoca", "si")
    misc.set_cmd(a, "autouscite", "no")
    misc.set_cmd(a, "noseguimi")
    misc.set_cmd(a, "noseguimi", "forse")
    misc.set_cmd(a, "fuga", "20")
    misc.set_cmd(a, "fuga", "300")
    misc.set_cmd(a, "fuga")
    assert set(a.preferences) == {"nosummon", "noautoexits", "flee=20"}
    assert keys(said) == ["commands.misc.set.value"] * 3 + ["commands.misc.set.to_what", "commands.misc.set.flee_set",
                                                            "commands.misc.set.flee_range", "commands.misc.set.flee_show"]
    said.clear()
    misc.set_cmd(a)
    assert keys(said)[0] == "commands.misc.set.header" and len(said) == 9


def test_follow_is_refused_by_noseguimi(fake_world: Any, tmp_path: Path) -> None:
    w, room = world(fake_world, tmp_path)
    a, said = person(room, "Alfa", w)
    b, _ = person(room, "Beta", w)
    b.preferences = ["nofollow"]
    movement.follow(a, "Beta")  # type: ignore[arg-type]
    assert keys(said) == ["commands.misc.set.refuses_follow"] and a.following is None
    b.preferences = []
    movement.follow(a, "Beta")  # type: ignore[arg-type]
    assert a.following is b


def test_autouscite_shows_the_exits_once_after_moving(monkeypatch) -> None:
    """Dopo un movimento le uscite compaiono una volta sola con `autouscite` acceso, mai con `autouscite` spento; `look` le mostra sempre."""
    from pachimud.server import player as player_module
    from pachimud.server.player import Player

    monkeypatch.setattr(player_module, "follow_trace", lambda ch: None)
    room = NS(is_void=False, show=lambda ch, brief=False, exits=True: "stanza" + (" Exits: n" if exits else ""), show_exits=lambda ch: "Exits: n")
    ch: Any = NS(room=room, preferences=[])
    out: list[str] = []
    fake: Any = NS(actor=ch, character=ch, write=out.append, send_room_info=lambda: None, gmcp_italian=False)
    counts = []
    for moved, autoexits in ((True, True), (True, False), (False, False)):
        settings.set_on(ch, "autouscite", autoexits)
        out.clear()
        Player.show_room(fake, moved=moved)
        counts.append("".join(out).count("Exits"))
    assert counts == [1, 0, 1]
