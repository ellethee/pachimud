"""`challenge` (`sfida`): sfide uno contro uno (manuale del giocatore 8.3, p. 111-113): `sfida <pg> <oggetto>`, `info`, `tempo`,
`statistiche`, `classifica`. Le regole stanno in `service.py`; l'alias italiano e' in `aliases`."""

from __future__ import annotations

from pachimud.api import command
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.extras.challenge import service as duel

GROUP = "duel"
GROUP_DESCRIPTION = "Sfide"
P = f"commands.{GROUP}"


def _online(ch: Character, name: str) -> Character | None:
    """Il giocatore connesso il cui nome inizia per `name`."""
    return next((c for c in duel._everyone_online(ch.srv) if c.name.lower().startswith(name.lower())), None)


@command("challenge", aliases=("sfida",), min_position=Position.RESTING)
def challenge(character: Creature, *words: str) -> None:
    """Sfide uno contro uno: `challenge <pg> <oggetto in palio>` (lancia, accetta, conferma), `info`, `time`, `stats`, `ranking`.
    usage: challenge <pg> <oggetto> | info | time | stats | ranking
    """
    ch = character
    if not isinstance(ch, Character) or ch.player is None:
        return
    sub = words[0].lower() if words else ""
    if sub in ("info", "tempo", "time"):
        d = duel.active(ch)
        if d is None:
            ch.message(ch.t(f"{P}.none"))
        else:
            phase, secs = duel.remaining(d)
            ch.message(ch.t(f"{P}.{phase}", other=d.other(ch).name, minutes=secs // 60, seconds=secs % 60))
    elif sub in ("statistiche", "stats"):
        s = duel.stats(ch)
        ch.message(ch.t(f"{P}.stats", wins=s["wins"], losses=s["losses"], points=s["points"]))
    elif sub in ("classifica", "ranking"):
        rows = duel.ranking(ch.srv)
        lines = [ch.t(f"{P}.ranking_line", pos=i, name=c.name, points=duel.stats(c)["points"]) for i, c in enumerate(rows, 1)]
        ch.tell(ch.t(f"{P}.ranking_header"), *(lines or [ch.t(f"{P}.ranking_empty")]))
    elif not words:
        ch.message(ch.t(f"{P}.usage"))
    elif (target := _online(ch, words[0])) is None:
        ch.message(ch.t(f"{P}.nobody"))
    else:
        duel.request(ch, target, words[1] if len(words) > 1 else "")
