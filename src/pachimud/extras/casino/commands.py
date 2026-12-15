"""`play` (`gioca`): la slot machine, solo in una stanza con la spec `casa_da_gioco`. Le regole stanno in `service.py`."""

from __future__ import annotations

from pachimud.api import command
from pachimud.common.helpers.numbers import is_uint
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.extras.casino import service
from pachimud.spec.registry import spec_of

GROUP = "casino"
GROUP_DESCRIPTION = "Casa da gioco"
P = f"commands.{GROUP}"


@command("play", aliases=("gioca",), min_position=Position.RESTING)
def play(character: Creature, *words: str) -> None:
    """Gioca alla slot machine della casa da gioco con una puntata in oro (di serie la minima).
    usage: play [puntata]
    """
    ch = character
    if not isinstance(ch, Character) or ch.player is None:
        return
    if spec_of("room", ch.room) != service.ROOM_SPEC:
        ch.message(ch.t(f"{P}.errors.not_here"))
        return
    cfg = service.settings(ch)
    bet = cfg.min_bet
    if words:
        if not is_uint(words[0]):
            ch.message(ch.t(f"{P}.errors.usage"))
            return
        bet = int(words[0])
    if not cfg.min_bet <= bet <= cfg.max_bet:
        ch.message(ch.t(f"{P}.errors.limits", min=cfg.min_bet, max=cfg.max_bet))
        return
    if ch.gold < bet:
        ch.message(ch.t(f"{P}.errors.poor", bet=bet))
        return
    reels, won, jackpot = service.play(ch, bet)
    lines = [ch.t(f"{P}.play.reels", reels=" | ".join(ch.t(f"{P}.symbols.{s}") for s in reels), bet=bet)]
    if jackpot:
        lines.append(ch.t(f"{P}.play.jackpot", amount=won))
    elif won:
        lines.append(ch.t(f"{P}.play.win", amount=won))
    else:
        lines.append(ch.t(f"{P}.play.lose"))
    lines.append(ch.t(f"{P}.play.pool", amount=service.pool(cfg)))
    ch.tell(*lines)
