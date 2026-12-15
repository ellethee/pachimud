"""F11.4: tetti e controlli di robustezza (input numerici, segnalazioni, buffer di output, log, timestamp)."""

import logging
import logging.handlers
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud.common.helpers.numbers import is_int, is_uint


def test_superscript_digits_are_not_numbers() -> None:
    """`'²'.isdigit()` e' vero e `int('²')` lancia: i comandi usano le funzioni condivise."""
    assert not is_uint("²") and not is_int("-²") and not is_uint("٣")
    assert is_uint("42") and is_int("-7") and not is_uint("-7") and not is_int("")
    from pachimud.command.bank import _amount

    assert _amount(("²",)) == 0 and _amount(("-5",)) == -5


def test_notes_have_a_line_and_file_cap(tmp_path: Path) -> None:
    from pachimud.command import misc

    got: list[str] = []
    ch = NS(name="Ann", room=NS(vnum=1), srv=NS(cfg=NS(reports_dir=str(tmp_path))), t=lambda k, **_: k, message=got.append)
    misc._note(ch, "bug", ("x" * 5000,), True)  # type: ignore[arg-type]
    assert len((tmp_path / "bug.txt").read_text().strip()) < misc.NOTE_MAX_LINE + 40
    (tmp_path / "bug.txt").write_text("a" * (misc.NOTE_MAX_FILE + 1))
    misc._note(ch, "bug", ("ciao",), True)  # type: ignore[arg-type]
    assert got[-1] == "commands.misc.bug.error"


def test_title_too_long_is_refused() -> None:
    from pachimud.command.players import title

    got: list[str] = []
    ch: Any = NS(title="old", levels={"mage": 30}, level=30, position=8, t=lambda k, **_: k, message=got.append)
    title(ch, "x" * 300)
    assert ch.title == "old" and got == ["commands.players.title.too_long"]


def test_write_closes_a_client_that_does_not_read() -> None:
    from pachimud.server.player import MAX_OUTPUT_BUFFER, Player

    closed: list[bool] = []
    written: list[str] = []
    transport = NS(get_write_buffer_size=lambda: MAX_OUTPUT_BUFFER + 1)
    writer = NS(_transport=transport, write=written.append, close=lambda: closed.append(True))
    player: Any = NS(writer=writer, snoop_by=None, ip="1.2.3.4")
    Player.write(player, "ciao")
    assert closed and not written


def test_log_file_rotates_and_is_configurable(tmp_path: Path) -> None:
    from pachimud.config.logging import apply_logging_config

    apply_logging_config({"file": str(tmp_path / "x.log"), "max_bytes": 1000, "backup_count": 2})
    handlers = [h for h in logging.getLogger().handlers if isinstance(h, logging.handlers.RotatingFileHandler)]
    assert handlers and handlers[0].maxBytes == 1000 and handlers[0].backupCount == 2
    assert handlers[0].baseFilename == str(tmp_path / "x.log")


def test_gmcp_payload_is_not_logged(caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.server.player import Player

    caplog.set_level(logging.DEBUG)
    import pachimud.server.player as module

    player: Any = NS(debug_mode=False, _gmcp_tokens=float(module.GMCP_BURST), _gmcp_at=module.time.monotonic())

    monkeypatch.setattr(module, "gmcp_router", NS(dispatch=lambda *a: _noop()))
    monkeypatch.setattr(module, "spawn", lambda coro: coro.close())
    Player.on_gmcp(player, "Core.Hello", {"secret": "tell-privato"})
    assert "tell-privato" not in caplog.text


async def _noop() -> None:
    return None


def test_player_input_never_goes_through_isdigit() -> None:
    """Dove un numero lo scrive il giocatore si usa `is_uint`/`is_int`: `isdigit()` accetta `²` e poi `int()` lancia (comando fallito)."""
    root = Path(__file__).resolve().parents[1] / "src" / "pachimud"
    guarded = ["command/redit.py", "command/equipment.py", "trigger/engine.py", "extras/casino/commands.py", "extras/clanwar/commands.py",
               "extras/joust/commands.py", "extras/wild/commands.py", "extras/favor/triggers.py"]
    assert [f for f in guarded if ".isdigit()" in (root / f).read_text()] == []


def test_online_helpers_skip_connecting_players_and_match_names() -> None:
    """`online_characters` salta chi e' al login (senza personaggio); `find_online` cerca per nome, esatto o per inizio."""
    from pachimud.common.helpers.online import find_online, online_characters

    ada, boris = NS(name="Ada"), NS(name="Boris")
    srv = NS(pcs={1: NS(character=ada), 2: NS(character=None), 3: NS(), 4: NS(character=boris)})
    assert online_characters(srv) == [ada, boris] and online_characters(NS()) == []
    assert find_online(srv, "ada") is ada and find_online(srv, "bor") is None and find_online(srv, "bor", prefix=True) is boris
