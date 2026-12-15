"""Taglie (manuale del giocatore 9.6, p. 158): `ransom` (`riscatto`) e `hunters` (`cacciatori`), nella stanza della guarnigione.

Le regole stanno in `service.py`; i nomi italiani sono alias in `aliases` del decoratore."""

from __future__ import annotations

from pachimud.api import command
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.extras.bounty import service as bounty
from pachimud.spec.registry import spec_of

GROUP = "bounty"
GROUP_DESCRIPTION = "Taglie"
P = f"commands.{GROUP}"


def _at_garrison(ch: Creature) -> Character | None:
    """Il personaggio se e' un giocatore nella guarnigione (stanza con la spec `guarnigione`); altrimenti avvisa e ritorna `None`."""
    if not isinstance(ch, Character) or ch.player is None:
        return None
    if spec_of("room", ch.room) != "guarnigione":
        ch.message(ch.t(f"{P}.errors.not_here"))
        return None
    return ch


@command("ransom", aliases=("riscatto",), min_position=Position.RESTING)
def ransom(character: Creature, *words: str) -> None:
    """Paga le taglie che pendono su di te (solo nella guarnigione): i cacciatori smettono di cercarti.
    usage: ransom
    """
    if (ch := _at_garrison(character)) is None:
        return
    if not bounty.total(ch):
        ch.message(ch.t(f"{P}.ransom.none"))
    elif not (paid := bounty.pay(ch)):
        ch.message(ch.t(f"{P}.ransom.not_enough", amount=bounty.total(ch)))
    else:
        ch.message(ch.t(f"{P}.ransom.paid", amount=paid))


@command("hunters", aliases=("cacciatori",), min_position=Position.RESTING)
def hunters(character: Creature, *words: str) -> None:
    """Dice, dietro un piccolo obolo, quali cacciatori di taglie sono sulle tue tracce (solo nella guarnigione).
    usage: hunters
    """
    if (ch := _at_garrison(character)) is None:
        return
    entries = bounty.state(ch)["hunters"]
    if not entries:
        ch.message(ch.t(f"{P}.hunters.none"))
    elif ch.gold < bounty.HUNTERS_FEE:
        ch.message(ch.t(f"{P}.hunters.fee", fee=bounty.HUNTERS_FEE))
    else:
        ch.gold -= bounty.HUNTERS_FEE
        names = {m.ext.get("bounty_id"): m.name for m in bounty.hunters_of(ch)}
        ch.tell(ch.t(f"{P}.hunters.header"), *(ch.t(f"{P}.hunters.line", hunter=names.get(e["id"], "?"), amount=e["amount"], victim=e["victim"]) for e in entries))
