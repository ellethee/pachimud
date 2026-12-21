"""Comandi vari: brief, compact, commands, news, levels, report, bug/idea/typo, junk, split, gtell, stopfight, pray."""

import asyncio
from pathlib import Path
from fakes import NS, words_i18n
from typing import Any

import pytest

from pachimud.character.character import Character
from pachimud.command import misc
from pachimud.command.registry import COMMANDS
from pachimud.config.paths import PACKAGED_DEFINITIONS


def person(room: Any, name: str, srv: Any, lang: str = "en", **kw: Any) -> tuple[Character, list[str]]:
    got: list[str] = []
    player = NS(language=lang, server=srv, t=lambda key, **a: f"{key} {a}" if a else key,
                send_message=got.append, tell=lambda *lines: got.extend(lines), writelines=lambda *l: got.extend(l))
    c = Character(srv=srv, name=name, hit_points_current=10, hit_points_max=10, mana_current=20, mana_max=20,
                  move_current=20, move_max=20, player=player, **kw)
    c.room = room
    room.characters_present.append(c)
    srv.pcs[name] = NS(character=c)
    return c, got


def keys(lines: list[str]) -> list[str]:
    """Le chiavi dei messaggi (il giocatore finto accoda i parametri)."""
    return [line.split(" ", 1)[0] for line in lines]


def world(fake_world: Any, tmp_path: Path) -> tuple[Any, Any]:
    w, room, _ = fake_world
    w.pcs, w.mobs = {}, {}
    w.cfg = NS(default_language="en", definition_roots=[PACKAGED_DEFINITIONS], reports_dir=str(tmp_path))
    w.i18n = words_i18n()
    room.flags = []
    return w, room


def test_brief_e_compact_sono_interruttori(fake_world: Any, tmp_path: Path) -> None:
    w, room = world(fake_world, tmp_path)
    a, said = person(room, "Alfa", w)
    COMMANDS["brief"](a)  # dichiarati in YAML (`type: toggle`)
    COMMANDS["compact"](a)
    assert a.preferences == ["brief", "compact"] and keys(said) == ["commands.misc.brief.on", "commands.misc.compact.on"]
    COMMANDS["brief"](a)
    assert a.preferences == ["compact"]


def test_testi_lunghi_nella_lingua_del_giocatore(fake_world: Any, tmp_path: Path) -> None:
    w, room = world(fake_world, tmp_path)
    a, said = person(room, "Alfa", w, lang="it")
    COMMANDS["news"](a)  # testi dichiarati in YAML (`type: text`)
    COMMANDS["credits"](a)
    assert said[0] == "Nessuna novita'." and "PachiMud" in said[1]


def test_commands_elenca_solo_quelli_del_livello(fake_world: Any, tmp_path: Path) -> None:
    w, room = world(fake_world, tmp_path)
    a, said = person(room, "Alfa", w)
    asyncio.run(misc.commands_cmd(a, "0"))  # ora asincrono (pager) e con categorie
    text = "\n".join(said)
    assert "look" in text and "reloadzone" not in text and COMMANDS["stat"].min_level > 0


def test_bug_idea_typo_scrivono_il_file(fake_world: Any, tmp_path: Path) -> None:
    w, room = world(fake_world, tmp_path)
    a, said = person(room, "Alfa", w)
    misc.bug(a, "ciao", "mondo")
    misc.idea(a)
    assert keys(said) == ["commands.misc.bug.done", "commands.misc.idea.what"]
    assert (tmp_path / "bug.txt").read_text() == "**Alfa[1]: ciao mondo\n"


def test_split_divide_le_monete_nel_gruppo(fake_world: Any, tmp_path: Path) -> None:
    w, room = world(fake_world, tmp_path)
    a, _ = person(room, "Alfa", w, gold=100)
    b, _ = person(room, "Beta", w, gold=0)
    a.grouped = b.grouped = True
    b.following = a
    a.followers = [b]
    misc.split(a, "50")
    assert (a.gold, b.gold) == (75, 25)
    misc.split(a, "1000")  # troppo


def test_gtell_arriva_a_tutto_il_gruppo_anche_lontano(fake_world: Any, tmp_path: Path) -> None:
    w, room = world(fake_world, tmp_path)
    _, other_room, _ = fake_world[0], fake_world[2], None
    a, said_a = person(room, "Alfa", w)
    b, said_b = person(room, "Beta", w)
    b.room = other_room  # un'altra stanza
    a.grouped = b.grouped = True
    b.following = a
    a.followers = [b]
    misc.gtell(a, "ciao")
    assert any("gtell.other" in line and "ciao" in line for line in said_b)
    c, said_c = person(room, "Gamma", w)
    misc.gtell(c, "x")
    assert keys(said_c) == ["commands.misc.gtell.nogroup"]


def test_pray_una_volta_al_giorno(fake_world: Any, tmp_path: Path) -> None:
    w, room = world(fake_world, tmp_path)
    a, said = person(room, "Alfa", w)
    misc.pray(a, "Dio", "aiuto")
    assert "PRAYER" in a.affects
    said.clear()
    misc.pray(a, "Dio", "aiuto")
    assert keys(said) == ["commands.misc.pray.already"]


def test_il_parser_separa_apice_e_due_punti() -> None:
    from pachimud.command.parser import parse

    assert parse("'ciao a tutti")[0] is COMMANDS["say"] and parse(":sorride")[0] is COMMANDS["emote"]


def test_telepathy_solo_psionici_e_costa_mana(fake_world: Any, tmp_path: Path, stock_classes: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.character.classes.base_class import BaseClass
    from pachimud.extras import psionic

    monkeypatch.setitem(stock_classes, "psi", BaseClass.load_from_yaml(psionic.definitions_path / "classes" / "psi.yaml"))  # la classe e' dell'estensione
    w, room = world(fake_world, tmp_path)
    a, said_a = person(room, "Alfa", w, class_levels={"psi": 5})
    b, said_b = person(room, "Beta", w)
    misc.telepathy(a, "Beta", "ciao")
    assert a.mana_current == 15 and keys(said_b) == ["commands.misc.telepathy.other"]
    c, said_c = person(room, "Gamma", w)
    misc.telepathy(c, "Alfa", "x")
    assert keys(said_c) == ["commands.misc.telepathy.not_psi"]


def test_set_pkill(fake_world: Any, tmp_path: Path) -> None:
    w, room = world(fake_world, tmp_path)
    a, said = person(room, "Alfa", w)
    misc.set_cmd(a, "pkill")
    misc.set_cmd(a, "pkill", "enable")
    assert keys(said) == ["commands.misc.set.pkill_usage", "commands.misc.set.pkill_read", "commands.misc.set.pkill_read"]


def test_spy_da_scrying_con_l_abilita(fake_world: Any, tmp_path: Path, monkeypatch: Any) -> None:
    from pachimud.command import explore_skills

    monkeypatch.setattr(explore_skills, "randint", lambda lo, hi: 1)  # con 100% la prova fallisce ancora con 101 (1%)
    w, room = world(fake_world, tmp_path)
    a, _ = person(room, "Alfa", w, class_levels={"ranger": 5}, skill_percentages={"spy": 100})
    explore_skills.spy_cmd(a)
    assert a.affects["SCRYING"] == 11 and a.affects["SPY"] == 11


def test_livelli_formato(fake_world: Any, tmp_path: Path) -> None:
    """`livelli <classe>`: titolo in maiuscolo, righe `[ n] da - a  [diff] : titolo` con il punto delle migliaia."""
    from pachimud.character.classes.schema.loader_class import ClassTitle, LoaderClass

    w, room = world(fake_world, tmp_path)
    titles = [ClassTitle(male=n, female=n) for n in ("", "Delinquente", "Apprendista", "Rapinatore")]
    cls = LoaderClass(class_id="thief", abbreviation="Th", exp_per_level=[0, 1, 1000, 2500, 4750], titles=titles)
    w.class_manager = NS(classes={"thief": cls})
    a, said = person(room, "Alfa", w, lang="it")
    asyncio.run(misc.levels(a, "th"))
    assert "CLASS.THIEF.NAME" in said[0] and "LOGIN.CLASS" not in said[0], said[0]  # chiave del catalogo `class.<id>.name` (non `login.class...`)
    assert said[1] == "" and said[2] == "[ 1]           1 -       1.000  [       999] : Delinquente"
    assert said[4] == "[ 3]       2.500                [         0] : Rapinatore"
