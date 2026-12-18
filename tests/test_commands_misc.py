"""Porte chiuse con genere, WithPlayer su un comando registrato, comando `locale` e `--version`."""

import inspect
from pathlib import Path
from typing import Any
from fakes import NS

import pytest
from typer.testing import CliRunner

from pachimud.command.movement import move
from pachimud.zone.room.enums import Direction, DoorFlag
from pachimud.zone.room.room import Exit

ROOT = Path(__file__).parent.parent


def _walker(exit_: Exit) -> NS:
    said: list[str] = []
    room = NS(is_void=False, exits={exit_.direction: exit_})
    return NS(room=room, fighting=None, gender="other", t=lambda key, **kw: f"{key}:{kw.get('door', '')}", message=said.append, said=said)


def _closed(**kw) -> Exit:
    return Exit(direction=Direction.NORTH, target_vnum=5, door_flag=DoorFlag.CLOSABLE, is_open=False, **kw)


def test_closed_door_message_follows_keyword_and_gender() -> None:
    for exit_, expected in (
        (_closed(keywords="portone grande", is_male=True), "commands.movement.move.errors.door_closed_male:portone"),
        (_closed(keywords="porta"), "commands.movement.move.errors.door_closed_female:porta"),
        (_closed(), "commands.movement.move.errors.door_closed:"),
        (_closed(keywords="secret"), "commands.movement.move.errors.no_exit:"),  # non rivela la porta
    ):
        walker = _walker(exit_)
        move(walker, "north")
        assert walker.said == [expected]


def test_with_player_registered_command_skips_mobs() -> None:
    from pachimud.command.args import WithPlayer
    from pachimud.command.registry import COMMANDS, GROUPS, command

    calls: list[str] = []

    @command("zz_playeronly", group="test")
    def zz_playeronly(character: WithPlayer, *_: str) -> None:
        calls.append(character.name)

    try:
        COMMANDS["zz_playeronly"](NS(name="mob", player=None))
        COMMANDS["zz_playeronly"](NS(name="pg", player=object()))
    finally:
        COMMANDS.pop("zz_playeronly", None)
        GROUPS.pop("test", None)  # il comando di prova non deve finire nei test dell'help
    assert calls == ["pg"]


def test_locale_check_and_find(cfg_path) -> None:
    from pachimud import app

    runner = CliRunner()
    checked = runner.invoke(app, ["locale", "check", "--cfg-path", str(cfg_path)])
    assert checked.exit_code == 0 and " 0 errori." in checked.output
    assert runner.invoke(app, ["locale", "find", "chiusa", "--cfg-path", str(cfg_path)]).exit_code == 0


def test_locale_check_ignores_the_extras_that_are_off(tmp_path: Path) -> None:
    """Le chiavi usate dal codice di un'estensione spenta stanno nei suoi cataloghi, che non si caricano: non mancano."""
    from pachimud import app

    config = tmp_path / "pachimud.yaml"
    config.write_text('database_url: "sqlite+aiosqlite:///x.db"\n', encoding="utf-8")
    checked = CliRunner().invoke(app, ["locale", "check", "--cfg-path", str(config)])
    assert "usata nel codice ma non definita" not in checked.output


def test_version_has_one_source_pyproject() -> None:
    """`pachimud --version` (come MSSP, livectl e `world`) legge la versione del pacchetto installato, che viene da pyproject.toml."""
    import tomllib
    from importlib.metadata import version

    from pachimud import app

    declared = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    result = CliRunner().invoke(app, ["--version"])
    assert result.exit_code == 0 and result.output.strip() == version("pachimud") == declared


def test_version_works_from_a_read_only_folder(tmp_path: Path) -> None:
    """Il file di log si apre alla prima riga: `pachimud --version` non lo crea e non si rompe se la cartella non e' scrivibile."""
    import subprocess
    import sys

    tmp_path.chmod(0o500)
    try:
        done = subprocess.run([sys.executable, "-c", "import sys; from pachimud import cli; sys.argv = ['pachimud', '--version']; cli()"],
                              cwd=tmp_path, capture_output=True, text=True, timeout=60)
    finally:
        tmp_path.chmod(0o700)
    assert done.returncode == 0, done.stderr
    assert not (tmp_path / "app.log").exists()


def test_unmount_clears_both_sides() -> None:
    from pachimud.command.movement import unmount

    said: list[str] = []
    horse = NS(ridden_by=None)
    rider = NS(mounted_on=horse, message=said.append, t=lambda key, **_: key, qrm=lambda **kw: said.append(kw["to_me"]))
    horse.ridden_by = rider
    unmount(rider)
    assert rider.mounted_on is None and horse.ridden_by is None and said == ["commands.movement.unmount.player.stop"]
    unmount(rider)
    assert said[-1] == "commands.movement.unmount.errors.not_mounted"


def test_companions_move_with_leader_and_detach_clears_links(monkeypatch, fake_world) -> None:
    from pachimud.character.creature import Creature
    from pachimud.character.enums import Position

    world, old, new = fake_world
    monkeypatch.setattr("pachimud.command.movement.move", lambda c, d: c.move_to_room(new.vnum, d))  # i controlli di `move`: test_audit_f112
    leader, fan, horse, stay = (Creature(name=n, srv=world) for n in "lfhs")
    for c in (leader, fan, horse, stay):
        c.room = old
    fan.following, stay.following = leader, leader
    leader.followers = [fan, stay]
    horse.ridden_by, leader.mounted_on = leader, horse
    stay.position = Position.SLEEPING
    leader.move_to_room(new.vnum, "north")
    assert leader.room is fan.room is horse.room is new and stay.room is old  # chi dorme resta
    leader.detach()
    assert fan.following is None and not leader.followers and horse.ridden_by is None and leader.mounted_on is None


def test_get_exit_target_empty_and_prefix_order() -> None:
    from pachimud.common.helpers.target import get_exit_target

    south = Exit(direction=Direction.SOUTH, target_vnum=1, keywords="entrata")
    east = Exit(direction=Direction.EAST, target_vnum=2, keywords="ingresso")
    me: Any = NS(room=NS(exits={Direction.SOUTH: south, Direction.EAST: east}))  # inserite in ordine "sbagliato"
    assert get_exit_target(me, "") is None
    assert get_exit_target(me, "e") is east  # prefisso di "east" e di "entrata": vince l'ordine delle direzioni
    assert get_exit_target(me, "entr") is south


def test_show_exits_marks_closed_doors_and_hides_secret_ones() -> None:
    from pachimud.zone.room.room import Room

    target = NS(name="Piazza")
    manager = NS(rooms={5: target}, cfg=NS(exits_colors=None))
    exits = {
        Direction.NORTH: _closed(),
        Direction.EAST: Exit(direction=Direction.EAST, target_vnum=5),
        Direction.SOUTH: Exit(direction=Direction.SOUTH, target_vnum=5, door_flag=DoorFlag.CLOSABLE, keywords="secret"),
        Direction.WEST: Exit(direction=Direction.WEST, target_vnum=99),  # stanza non caricata: saltata
    }
    here = NS(rooms=manager.rooms, characters_present=[])
    for exit_ in exits.values():
        exit_.room = here
    out = Room.show_exits(NS(exits=exits, manager=manager, cfg=manager.cfg, vnum=1), NS(t=lambda key: key))
    assert "room.exit_closed" in out and out.count("Piazza") == 2 and "directions.south" not in out


def test_look_exit_uses_exit_description() -> None:
    from pachimud.common.helpers.target import get_param

    me = NS(name="pg", gender="other", t=lambda key, **_: key)
    plain = Exit(direction=Direction.NORTH, target_vnum=5, description="Un sentiero.")
    plain.room = NS(rooms={5: NS(name="Bosco", description="Alberi.")})
    assert get_param(me, plain)["long"] == "Un sentiero."
    plain.description = None
    assert get_param(me, plain)["long"] == ""  # il comando dira' "nulla di speciale"


def test_follow_and_mount_checks() -> None:
    from pachimud.character.creature import Creature

    said: list[str] = []
    a, b = Creature(name="a"), Creature(name="b")
    for c in (a, b):
        object.__setattr__(c, "message", said.append)
        object.__setattr__(c, "t", lambda key, **_: key)
        object.__setattr__(c, "qrm", lambda **kw: said.append(kw["to_me"]))
    a.follow(a)
    a.follow(b)
    a.follow(b)
    assert said == [
        "commands.movement.unfollow.errors.not_following",
        "commands.movement.follow.player.start",
        "commands.movement.follow.errors.already_following_target",
    ] and a.following is b and b.followers == [a]
    a.follow(a)
    assert a.following is None and b.followers == []


def test_locale_new_creates_skeleton_in_every_language(tmp_path: Path) -> None:
    from pachimud import app

    for lang in ("en", "it"):
        (tmp_path / "locales" / lang).mkdir(parents=True)
    runner = CliRunner()
    args = ["locale", "new", "commands/test/foo", "--locales", str(tmp_path / "locales")]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    for lang in ("en", "it"):
        text = (tmp_path / "locales" / lang / "commands/test/foo.yaml").read_text()
        assert text.startswith("# Chiavi con prefisso 'commands.test.'")
    assert runner.invoke(app, args).exit_code != 0  # esiste


def test_look_at_object_and_exit_without_description_say_nothing_special(make_object) -> None:
    from pachimud.command.explore import look_at

    said: list[str] = []
    me = NS(name="pg", gender="other", t=lambda key, **_: key, message=said.append)
    look_at(me, make_object(long_description=""))
    assert said == ["commands.explore.look.player.nothing_special_obj"]
    look_at(me, make_object(long_description="Un sasso."))
    assert said[-1] == "Un sasso."


def test_help_table_fits_in_80_columns_and_shows_aliases() -> None:
    from pachimud.command import discover_commands
    from pachimud.command.help import _help_tables, help_table
    from pachimud.config.balance import balance
    from pachimud.command.registry import GROUPS

    discover_commands()
    _help_tables.clear()
    player = NS(language="x", t=lambda key, **_: key.rsplit(".", 1)[-1], server=NS(i18n=NS(has=lambda key: False)))
    text = help_table(player)
    assert all(len(line) <= balance.limits.help_width for line in text.splitlines()), max(map(len, text.splitlines()))
    assert len(text.splitlines()) > len(GROUPS)
    flat = " ".join(text.replace("│", " ").split())
    assert "north (n, nord)" in flat and "look (guarda, l, guardo, g)" in flat


@pytest.mark.parametrize("name", ["sit", "stand", "rest", "sleep"])
@pytest.mark.parametrize(("position", "key"), [("FIGHTING", "commands.position.{}.errors.fighting"), ("MOUNTED", "errors.not_while_mounted")])
def test_position_commands_refused_when_fighting_or_riding(name: str, position: str, key: str) -> None:
    from pachimud.character.creature import Creature
    from pachimud.character.enums import Position
    from pachimud.command.declared import _position

    said: list[str] = []
    ch = Creature(name="a")
    object.__setattr__(ch, "message", said.append)
    object.__setattr__(ch, "t", lambda k, **_: k)
    ch.position = Position[position]
    messages = {"already": "already", "fighting": f"commands.position.{name}.errors.fighting"}
    _position(name, {"position": {"sit": "SITTING", "stand": "STANDING", "rest": "RESTING", "sleep": "SLEEPING"}[name], "messages": messages})(ch)
    assert said == [key.format(name)] and ch.position == Position[position]


@pytest.mark.parametrize("position", ["INCAPACITATED", "STUNNED", "SLEEPING"])
@pytest.mark.parametrize("name", ["sit", "stand", "rest"])
def test_position_commands_do_not_raise_the_fallen(name: str, position: str) -> None:
    """Dalla posizione bassa non ci si rialza (un sonno magico non si aggira con `stand`)."""
    from pachimud.character.creature import Creature
    from pachimud.character.enums import Position
    from pachimud.command import discover_commands
    from pachimud.command.registry import execute_command

    discover_commands()
    ch = Creature(name="a")
    object.__setattr__(ch, "message", lambda *_: None)
    object.__setattr__(ch, "t", lambda k, **_: k)
    ch.position = Position[position]
    execute_command(ch, name)
    assert ch.position == Position[position]


@pytest.mark.parametrize("command_line", [("follow", "self"), ("unfollow", None)])
def test_charmed_cannot_leave_master(command_line: tuple[str, str | None]) -> None:
    from pachimud.character.creature import Creature
    from pachimud.command import movement

    said: list[str] = []
    slave, master = Creature(name="a"), Creature(name="b")
    object.__setattr__(slave, "message", said.append)
    object.__setattr__(slave, "t", lambda k, **_: k)
    object.__setattr__(slave, "is_affected", lambda a: a == "CHARM")
    slave.following = master
    master.followers.append(slave)
    if command_line[0] == "follow":
        inspect.unwrap(movement.follow)(slave, slave)  # senza l'iniezione degli argomenti: il bersaglio e' gia' la creatura
    else:
        movement.unfollow(slave)
    assert said == ["commands.movement.follow.errors.charmed"] and slave.following is master


def test_paralyzed_runs_no_command_and_quitting_while_dying_kills() -> None:
    from pachimud.character.creature import Creature
    from pachimud.character.enums import Position
    from pachimud.command import discover_commands
    from pachimud.command.registry import execute_command

    discover_commands()
    said: list[str] = []
    ch = Creature(name="a")
    object.__setattr__(ch, "message", said.append)
    object.__setattr__(ch, "t", lambda k, **_: k)
    ch.affects["PARALYSIS"] = 1
    execute_command(ch, "quit")
    assert said == ["fight.denied.paralyzed"]
    ch.affects.clear()
    said.clear()
    died: list[bool] = []
    object.__setattr__(ch, "player", NS(quitting=False))
    object.__setattr__(ch, "die", lambda *_: died.append(True))
    ch.position = Position.INCAPACITATED
    execute_command(ch, "quit")
    assert died == [True] and said == ["commands.session.quit.errors.dying"] and not ch.player.quitting
