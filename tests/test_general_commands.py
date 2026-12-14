"""Comandi semplici: land, light, compare, colors, channels, followers, experience e il canale `parlo`."""

from types import SimpleNamespace as NS
from typing import Any

from pachimud.character.enums import Position
from pachimud.command import general, discover_commands
from pachimud.command.parser import parse
from pachimud.command.registry import COMMANDS

from test_leveling import make


def _ch(**kw: Any) -> tuple[Any, list[str]]:
    """Un personaggio finto che accumula i messaggi (`t` restituisce la chiave seguita dai parametri)."""
    said: list[str] = []
    ch = NS(t=lambda key, **a: f"{key} {sorted(a.items())}" if a else key, message=said.append, tell=lambda *lines: said.extend(lines),
            position=Position.STANDING, hit_points_current=5, hit_points_max=5, affects={}, affect_mods={}, inventory=[], equipped={}, followers=[], preferences=[],
            is_affected=lambda name: False, room=NS(echo=lambda *a, **k: None), name="Bo", **kw)
    return ch, said


def _item(kind: str, keywords: str, **values: Any) -> Any:
    """Un oggetto finto: arma (`weapon_dice`) o armatura (`armor_class`)."""
    return NS(proto=NS(object_type=kind), keywords=keywords, short_description=keywords, weapon_dice=values.get("dice", (0, 0)),
              armor_class=values.get("ac", 0))


def test_land_ends_flight_only_when_flying() -> None:
    ch, said = _ch()
    general.land(ch)
    assert said == ["commands.general.land.not_flying"]
    ch.is_affected = lambda name: name == "FLYING"
    ch.affects["FLYING"] = 5
    general.land(ch)
    assert said[-1] == "commands.general.land.done" and "FLYING" not in ch.affects


def test_light_reports_the_room_light(monkeypatch: Any) -> None:
    ch, said = _ch()
    monkeypatch.setattr(general, "is_dark", lambda room: True)
    general.light(ch)
    monkeypatch.setattr(general, "is_dark", lambda room: False)
    general.light(ch)
    assert said == ["commands.general.light.dark", "commands.general.light.lit"]


def test_compare_weapons_and_armors() -> None:
    ch, said = _ch()
    ch.inventory = [_item("WEAPON", "spada", dice=(2, 6)), _item("WEAPON", "pugnale", dice=(1, 4)), _item("ARMOR", "elmo", ac=3), _item("ARMOR", "scudo", ac=5)]
    for words in (("spada", "pugnale"), ("pugnale", "spada"), ("elmo", "scudo"), ("spada", "elmo"), ("spada", "x"), ("spada",)):
        general.compare(ch, *words)
    assert [m.split(" ", 1)[0] for m in said] == [
        "commands.general.compare.better", "commands.general.compare.worse", "commands.general.compare.worse",
        "commands.general.compare.mismatch", "commands.general.compare.not_found", "commands.general.compare.usage"]


def test_channels_shows_muted_ones_and_colors_lists_sixteen() -> None:
    ch, said = _ch()
    ch.preferences = ["nogossip"]
    general.channels(ch)
    assert said[0] == "commands.general.channels.header" and len(said) == 6
    assert "commands.general.channels.off" in said[2] and "commands.general.channels.on" in said[1]
    said.clear()
    general.colors(ch)
    assert len(said) == 18 and "$c0015" in said[16]


def test_followers_lists_only_charmed_mobs() -> None:
    ch, said = _ch()
    general.followers(ch)
    pet = NS(is_mob=True, is_affected=lambda n: n == "CHARM", name="cane", hit_points_current=5, hit_points_max=9, affects={"CHARM": 12}, room=ch.room)
    ch.followers = [pet, NS(is_mob=False, is_affected=lambda n: True)]
    general.followers(ch)
    assert said[0] == "commands.general.followers.none" and said[1] == "commands.general.followers.header" and len(said) == 3


def test_experience_shows_missing_points_per_class() -> None:
    c, said = make("human", "warrior", "thief")
    general.experience(c)
    assert said[0].startswith("commands.general.experience.total") and len(said) == 3
    assert all(line.startswith("commands.general.experience.row") for line in said[1:])


def test_italian_names_and_unchanged_abbreviations() -> None:
    discover_commands()
    expected = {"atterro": "land", "luce": "light", "confronto": "compare", "colori": "colors", "canali": "channels",
                "seguaci": "followers", "esperienza": "experience", "parlo": "gossip", "chiacchiero": "gossip", "noparla": "nogossip", "stato": "status"}
    for alias, name in expected.items():
        assert COMMANDS[alias].name == name, alias
    for prefix in ("li", "lis", "co", "ch", "ex", "fo", "la"):
        func, _ = parse(prefix)
        assert func is None or func.name not in general.NAMES or prefix in COMMANDS, prefix
