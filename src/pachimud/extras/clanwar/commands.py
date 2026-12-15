"""`clanwar` (`clguerra`): `clanwar <sigla> <ore>` dichiara guerra, `clanwar yes|no` risponde, `clanwar` mostra lo stato. Le regole stanno in `service.py`."""

from __future__ import annotations

from pachimud.api import async_command
from pachimud.common.helpers.numbers import is_uint
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.extras.clanwar import service

GROUP = "clanwar"
GROUP_DESCRIPTION = "Guerre di clan"
P = f"commands.{GROUP}"


@async_command("clanwar", aliases=("clguerra",), min_position=Position.RESTING)
async def clanwar(character: Creature, *words: str) -> None:
    """Guerra di clan: `clanwar <sigla> <ore>` dichiara guerra a un clan (Cerchio di Guerra, inizio fra 48 ore +-4); `clanwar yes|no` risponde alla dichiarazione; senza argomenti mostra lo stato.
    usage: clanwar [<sigla> <ore> | yes | no]
    """
    ch = character
    if not isinstance(ch, Character) or ch.player is None:
        return
    word = words[0].lower() if words else ""
    if not words:
        line = service.stats_line(ch)
        ch.message(ch.t(f"{P}.{line[0]}", **line[1]) if line else ch.t(f"{P}.none"))
    elif len(words) == 1 and word in ("yes", "si", "sì", "no"):
        if error := await service.answer(ch, word != "no"):
            ch.message(ch.t(f"{P}.errors.{error}"))
    elif len(words) == 2 and is_uint(words[1]):
        from pachimud.extras.clan import service as clans  # in funzione: l'estensione dei clan puo' non essere accesa

        if (target := await clans.clan_by_tag(ch.srv, word)) is None:
            ch.message(ch.t(f"{P}.errors.no_clan"))
        elif error := await service.propose(ch, target.tag, int(words[1])):
            ch.message(ch.t(f"{P}.errors.{error}"))
    else:
        ch.message(ch.t(f"{P}.usage"))
