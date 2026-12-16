"""Posta fra giocatori: `mail <nome>` scrive una lettera, `check` dice se c'e' posta in attesa e `receive` la
ritira. Servono un impiegato (un mob con `postmaster: true`) nella stanza; spedire costa `STAMP_PRICE` monete."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.saving import is_immortal, max_level
from pachimud.messages import mail as mailbox
from pachimud.object.object import make_mail_letter

from .registry import async_command

if TYPE_CHECKING:
    from pachimud.mob.mob import Mob

GROUP = "mail"
GROUP_DESCRIPTION = "Posta"
P = f"commands.{GROUP}"
MIN_MAIL_LEVEL = 2
"""Livello minimo per spedire posta (`MIN_MAIL_LEVEL`)."""
STAMP_PRICE = 150
"""Monete per spedire una lettera (`STAMP_PRICE`)."""
MAX_MAIL_SIZE = 4000
"""Lunghezza massima di una lettera, in caratteri (`MAX_MAIL_SIZE`)."""


def postmaster_in_room(ch: Creature) -> Mob | None:
    """L'impiegato postale presente nella stanza, o `None`."""
    return cast("Mob | None", next((c for c in ch.room.characters_present if getattr(c, "postmaster", False)), None))


def _says(ch: Creature, mailman: Mob, key: str, **params: object) -> None:
    """L'impiegato parla a `ch` (`$n tells you`)."""
    ch.message(ch.t(f"{P}.says", mailman=mailman.short_description, text=ch.t(f"{P}.speech.{key}", **params)))


@async_command("mail")
async def mail_cmd(character: Creature, *words: str) -> None:
    """Spedisce una lettera a un giocatore (all'ufficio postale).
    usage: mail <giocatore>
    """
    ch = character
    if not isinstance(ch, Character) or ch.player is None or (mailman := postmaster_in_room(ch)) is None:
        if isinstance(ch, Character):
            ch.message(ch.t(f"{P}.errors.not_here"))
        return
    if max_level(ch) < MIN_MAIL_LEVEL:
        _says(ch, mailman, "level", level=MIN_MAIL_LEVEL)
    elif not words:
        _says(ch, mailman, "who")
    elif ch.gold < STAMP_PRICE and not is_immortal(ch):
        _says(ch, mailman, "no_money", price=STAMP_PRICE)
    elif (name := await mailbox.real_name(ch.srv, words[0])) is None:
        _says(ch, mailman, "unknown")
    else:
        ch.room.echo(f"{P}.room.writes", exclude=[ch], player=ch.name)
        _says(ch, mailman, "price", price=STAMP_PRICE)
        if not is_immortal(ch):
            ch.gold -= STAMP_PRICE  # si paga prima di aprire l'editor e non si rimborsa se si abbandona
        text = await ch.player.edit_text(ch.t(f"{P}.write.intro"), max_length=MAX_MAIL_SIZE)
        if text is None:
            return
        await mailbox.send(ch.srv, name, ch.name, text)
        ch.message(ch.t(f"{P}.write.sent", name=name))


@async_command("check")
async def check_cmd(character: Creature, *_: str) -> None:
    """Chiede all'impiegato se c'è posta in attesa.
    usage: check
    """
    ch = character
    if not isinstance(ch, Character) or (mailman := postmaster_in_room(ch)) is None:
        if isinstance(ch, Character):
            ch.message(ch.t(f"{P}.errors.not_here"))
        return
    _says(ch, mailman, "waiting" if await mailbox.has_mail(ch.srv, ch.name) else "none_check")


@async_command("receive")
async def receive_cmd(character: Creature, *_: str) -> None:
    """Ritira la posta in attesa: ogni lettera diventa un foglio che si legge con `read`.
    usage: receive
    """
    ch = character
    if not isinstance(ch, Character) or (mailman := postmaster_in_room(ch)) is None:
        if isinstance(ch, Character):
            ch.message(ch.t(f"{P}.errors.not_here"))
        return
    letters = await mailbox.pending(ch.srv, ch.name)
    if not letters:
        _says(ch, mailman, "none")
        return
    title = getattr(getattr(ch.srv, "cfg", None), "server_name", "PachiMud")
    for row in letters:
        header = ch.t(f"{P}.letter", server=title, date=f"{row.created_at:%d/%m/%Y %H:%M}", to=ch.name, sender=row.sender)
        ch.inventory.append(make_mail_letter(f"{header}\n\n{row.text}"))
        ch.message(ch.t(f"{P}.gives", mailman=mailman.short_description))
    ch.dirty = True
    await ch.save_instance()  # prima si salvano i fogli, poi si cancellano le lettere: un crash non le perde
    await mailbox.discard(ch.srv, letters)
