"""`joust` (`clgiostra`): `joust <n> <sigla>` sfida un clan, `joust si|no` risponde, `joust` mostra lo stato. Le regole stanno in `service.py`."""

from __future__ import annotations

from pachimud.api import async_command
from pachimud.common.helpers.numbers import is_uint
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.extras.joust import service

GROUP = "joust"
GROUP_DESCRIPTION = "Giostre di clan"
P = f"commands.{GROUP}"


@async_command("joust", aliases=("clgiostra",), min_position=Position.RESTING)
async def joust(character: Creature, *words: str) -> None:
    """Giostra di clan: `joust <n> <sigla>` sfida un clan con squadre di `n` giocatori (Cerchio di Comando); `joust yes|no` risponde alla sfida; senza argomenti mostra lo stato.
    usage: joust [<n> <sigla> | yes | no]
    """
    ch = character
    if not isinstance(ch, Character) or ch.player is None:
        return
    word = words[0].lower() if words else ""
    if not words:
        line = service.stats_line(ch)
        ch.message(ch.t(f"{P}.{line[0]}", **line[1]) if line else ch.t(f"{P}.none"))
    elif word in ("yes", "si", "sì", "no"):
        error = service.answer(ch, word != "no")
        if error:
            ch.message(ch.t(f"{P}.errors.{error}"))
    elif len(words) == 2 and is_uint(word):
        from pachimud.extras.clan import service as clans  # in funzione: l'estensione dei clan puo' non essere accesa

        if (target := await clans.clan_by_tag(ch.srv, words[1].lower())) is None:
            ch.message(ch.t(f"{P}.errors.no_clan"))
        elif error := service.propose(ch, int(word), target.tag):
            ch.message(ch.t(f"{P}.errors.{error}"))
    else:
        ch.message(ch.t(f"{P}.usage"))
