from pachimud.character.character import Character
from pachimud.command.stats import attribute_cmd, score_cmd, status_cmd
from pachimud.character.enums import Position
from pachimud.config.paths import PACKAGED_DEFINITIONS


class _Player:
    """Giocatore finto: traduce restituendo la chiave e i parametri."""

    def __init__(self) -> None:
        self.lines: list[str] = []

    def t(self, key: str, **kw) -> str:
        return f"{key} {kw}"

    def send_message(self, message: str) -> None:
        self.lines.append(message)

    def tell(self, *lines: str) -> None:
        self.lines.extend(lines)

    def writelines(self, *lines: str) -> None:
        self.lines.extend(lines)


def test_stats_commands_write_lines() -> None:
    player = _Player()
    c = Character(name="Pachi", player=player, strength=18, hit_points_current=5, hit_points_max=10, alignment=-500)  # type: ignore[arg-type]
    c.position = Position.SITTING
    attribute_cmd(c)
    assert len(player.lines) == 7 and any("'strength': 18" in l for l in player.lines)
    player.lines.clear()
    score_cmd(c)
    assert any("alignment.evil" in line for line in player.lines)
    assert any("position.sitting" in line for line in player.lines)
    player.lines.clear()
    status_cmd(c)
    assert len(player.lines) == 2


def test_body_and_bonus_helpers() -> None:
    from pachimud.character.body import SECS_PER_YEAR, age_years, hit_damage_bonus, random_body, tier
    from pachimud.character.race.enums import SizeType

    assert age_years(2 * SECS_PER_YEAR) == 19
    assert hit_damage_bonus(99) == hit_damage_bonus(25) and hit_damage_bonus(8) == (0, 0)
    assert tier(-5, (-3, -1, 1, 3)) == "awful" and tier(0, (-3, -1, 1, 3)) == "average" and tier(9, (-3, -1, 1, 3)) == "great"
    height, weight = random_body(SizeType.MEDIUM)
    assert 150 < height < 200 and 60 < weight < 80


def test_ensure_body_and_played() -> None:
    c = Character(name="Pachi")
    c.ensure_body(None, {})
    assert (c.hit_points_max, c.mana_max, c.move_max) == (20, 100, 100)
    c.session_start -= 120
    assert c.played >= 120
    c.close_session()
    assert c.played_seconds >= 120


def test_movement_costs_points() -> None:
    from pachimud.character.regen import tick_character

    c = Character(name="Pachi", move_current=0, move_max=10)
    tick_character(c)
    assert c.move_current > 0


def test_multiclass_levels() -> None:
    c = Character(name="Pachi", class_id="warrior", level=3)
    c.ensure_body(None, {})
    assert c.class_levels == {"warrior": 3}
    c.set_class_level("thief", 7)
    assert c.level == 7 and c.levels == {"warrior": 3, "thief": 7}
    c.set_class_level("thief", 0)
    assert c.levels == {"warrior": 3} and c.level == 3


def test_stat_works_for_pc_and_mob() -> None:
    from pachimud.command.stats import stat_lines
    from pachimud.mob.mob import Mob

    viewer = Character(name="Pachi", player=_Player(), class_id="warrior")  # type: ignore[arg-type]
    viewer.ensure_body(None, {})
    mob = Mob(name="topo", is_mob=True, vnum=400002, class_id="warrior", level=4, damage_dice_count=1, damage_die_size=4)
    mob_text = "\n".join(stat_lines(viewer, mob))
    assert "stat.mob" in mob_text and "'vnum': 400002" in mob_text and "'dice': '1d4+0'" in mob_text
    pc_text = "\n".join(stat_lines(viewer, viewer))
    assert "stat.pc" in pc_text and "stat.conditions" in pc_text and "stat.vnum" not in pc_text


def test_translator_keeps_color_tags() -> None:
    from pachimud.i18n.translator import Translator

    tr = Translator({"it": {"tell": "{R}Ti dice{x}: {message} {{lit}}"}}, "it")
    assert tr.t("tell", "it", message="ciao") == "{R}Ti dice{x}: ciao {lit}"


def test_reload_locale_command_keeps_old_catalogs_on_error() -> None:
    from types import SimpleNamespace as NS

    from pachimud.command.admin import reload_locale

    said: list[str] = []
    server = NS(reload_locales=lambda: 7)
    c = NS(name="Pachi", level=51, levels={}, player=NS(server=server), message=said.append, t=lambda key, **kw: f"{key}:{kw}")
    reload_locale(c)  # type: ignore[arg-type]
    assert "done" in said[0] and "'keys': 7" in said[0]

    def broken() -> int:
        raise ValueError("chiave doppia")

    server.reload_locales = broken
    reload_locale(c)  # type: ignore[arg-type]
    assert "failed" in said[1] and "chiave doppia" in said[1]


async def test_linkdead_stays_in_room_then_expires(fake_world) -> None:
    import time
    from types import SimpleNamespace as NS

    from pachimud.server.pachimud_server import PachimudServer

    world, start, _ = fake_world
    echoes: list[str] = []
    start.echo = lambda key, **kw: echoes.append(key)
    start.characters_present = []
    closed: list[str] = []
    c = Character(name="Pachi", srv=world)
    c.room = start

    class Closer:
        """Scrittore/lettore finto: registra la chiusura."""

        def __init__(self, tag: str) -> None:
            self.tag = tag

        def close(self) -> None:
            closed.append(self.tag)

        feed_eof = close  # il lettore di telnetlib3 si chiude con `feed_eof`

    player = NS(character=c, writer=Closer("w"), reader=Closer("r"), replaced=False, release_all=lambda: None)
    c.player = player  # type: ignore[assignment]
    srv = NS(cfg=NS(linkdead_timeout=60), pcs={player.writer: player}, linkdead={})

    PachimudServer.make_linkdead(srv, player)  # type: ignore[arg-type]
    assert c.player is None and c in start.characters_present and "Pachi" in srv.linkdead and not srv.pcs
    assert echoes == ["linkdead.lost"] and player.replaced and closed == ["r", "w"]

    async def no_save() -> bool:
        return False

    c.save_if_dirty = no_save  # type: ignore[method-assign]
    srv.linkdead["Pachi"] = (c, time.monotonic() - 61)
    srv.retire_linkdead = lambda name, rent=False: PachimudServer.retire_linkdead(srv, name, rent)  # type: ignore[arg-type]
    await PachimudServer.expire_linkdead(srv)  # type: ignore[arg-type]
    assert not srv.linkdead and c not in start.characters_present and echoes[-1] == "linkdead.gone"


def test_reload_commands_keeps_the_same_commands_and_restores_on_error(monkeypatch) -> None:
    import importlib

    from pachimud.command import admin
    from pachimud.command.registry import COMMANDS

    admin.reload_commands()  # importa tutti i moduli di comandi: da soli, i test non li hanno caricati tutti
    before = set(COMMANDS)
    count = admin.reload_commands()
    assert set(COMMANDS) == before and count == len(before)

    def boom(module):  # un modulo che non si ricarica
        raise SyntaxError("rotto")

    monkeypatch.setattr(importlib, "reload", boom)
    try:
        admin.reload_commands()
    except SyntaxError:
        pass
    assert set(COMMANDS) == before


def test_all_stock_classes_are_defined_and_coherent() -> None:
    """Le 11 classi di base, con tabelle complete e crescenti."""
    from pathlib import Path

    from pachimud.character.classes.base_class import BaseClass

    classes = [BaseClass.load_from_yaml(f) for f in sorted((PACKAGED_DEFINITIONS / "classes").glob("*.yaml"))]
    assert sorted(c.index or 0 for c in classes) == list(range(11))
    for c in classes:
        assert len(c.exp_per_level) == len(c.titles) == 61 and len(c.thac0) == 70, c.class_id
        assert c.exp_per_level == sorted(c.exp_per_level) and c.exp_per_level[:2] == [0, 1], c.class_id
        assert {k: len(v) for k, v in c.saving_throws.items()} == dict.fromkeys(("para", "rod", "petri", "breath", "spell"), 70)
        assert c.hp_gain and c.abbreviation and len(c.attrs_priority) == 6, c.class_id


def test_stat_e_solo_per_i_livelli_alti() -> None:
    """`stat` (da immortali) non si puo' usare da giocatori normali."""
    from pachimud.command.stats import stat_cmd

    player = _Player()
    c = Character(name="Pachi", player=player, class_levels={"warrior": 10})  # type: ignore[arg-type]
    stat_cmd(c)
    assert not any("stat.pc" in line for line in player.lines) and any("level_required" in line for line in player.lines)
    player.lines.clear()
    c.class_levels = {"warrior": 52}
    stat_cmd(c)
    assert any("stat.pc" in line for line in player.lines)


def test_tell_compact_toglie_le_righe_vuote_finali() -> None:
    """`compact` (PLR_COMPACT): niente riga vuota fra il messaggio e il prompt."""
    from types import SimpleNamespace

    from pachimud.server.player import Player

    out: list[str] = []
    fake = SimpleNamespace(write=lambda *m: out.append("".join(m)), character=SimpleNamespace(preferences=[]))
    Player.tell(fake, "ciao", "")  # type: ignore[arg-type]
    fake.character.preferences = ["compact"]
    Player.tell(fake, "ciao", "")  # type: ignore[arg-type]
    assert out == ["\r\nciao\r\n\r\n", "\r\nciao\r\n"]
