from fakes import NS
from typing import Any, cast

from pachimud.character.enums import Position
from pachimud.command.session import quit_cmd


def make_ch(fighting: bool) -> Any:
    sent: list[str] = []
    closed: list[int] = []
    player = NS(quitting=False, writer=NS(close=lambda: closed.append(1)), goodbye=lambda reason: sent.append(f"goodbye:{reason}"))
    room = NS(echo=lambda *a, **k: sent.append("room"))
    ch = NS(player=player, room=room, name="Bo", is_fighting=fighting, position=Position.STANDING, t=lambda k: k, message=sent.append)
    return ch, player, sent, closed


def test_quit_esce_e_segna_il_giocatore():
    ch, player, sent, closed = make_ch(False)
    quit_cmd(cast(Any, ch))
    assert player.quitting and closed == [1] and "room" in sent and "goodbye:quit" in sent


def test_quit_non_in_combattimento():
    ch, player, sent, closed = make_ch(True)
    quit_cmd(cast(Any, ch))
    assert not player.quitting and not closed
