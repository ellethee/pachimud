"""Locanda (`receptionist`): `offer` dice quanto costa custodire l'equipaggiamento e `rent` lascia il gioco
in pensione, e `forcerent` (immortali) manda in pensione un giocatore. Serve un receptionist (un mob con `receptionist: true`)
nella stanza; i conti sono in `character/rent.py`."""

from __future__ import annotations

from typing import Any, cast

from pachimud.character import rent as rent_mod
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.character.saving import max_level
from pachimud.zone.room.room import can_see

from .registry import async_command, command
from pachimud.hooks import quit_block

GROUP = "reception"
GROUP_DESCRIPTION = "Locanda"
P = f"commands.{GROUP}"
GREATER_GOD = 57
"""Livello minimo di `forcerent`."""


def receptionist_in_room(ch: Creature) -> Creature | None:
    """Il receptionist presente nella stanza, o `None`."""
    return next((c for c in ch.room.characters_present if getattr(c, "receptionist", False)), None)


def _says(ch: Creature, recep: Creature, key: str, **params: object) -> None:
    """Il receptionist parla a `ch` (`$n tells you`)."""
    ch.message(ch.t(f"{P}.says", receptionist=recep.short_description, text=ch.t(f"{P}.speech.{key}", **params)))  # type: ignore[attr-defined]


def _ready(ch: Creature) -> Creature | None:
    """Il receptionist con cui si puo' parlare; altrimenti la ragione e `None` (`receptionist`: non c'e', dorme, non ti vede)."""
    recep = receptionist_in_room(ch)
    if recep is None:
        ch.message(ch.t(f"{P}.errors.not_here"))
    elif recep.position <= Position.SLEEPING:
        ch.message(ch.t(f"{P}.errors.asleep", receptionist=recep.short_description))  # type: ignore[attr-defined]
        return None
    elif not can_see(recep, ch):
        _says(ch, recep, "blind")
        ch.room.echo(f"{P}.room.tears", exclude=[ch], receptionist=recep.short_description)  # type: ignore[attr-defined]
        return None
    return recep


def _failure(ch: Creature, recep: Creature, offer: rent_mod.RentOffer) -> None:
    """Perche' la locanda non puo' custodire l'equipaggiamento di `ch`."""
    if offer.failure == "refused" and offer.item is not None:
        _says(ch, recep, "refused", object=offer.item.short_description)
    elif offer.failure == "monk":
        ch.message(ch.t(f"{P}.errors.monk", cap=offer.cap))
    elif offer.failure in ("limited", "too_many"):
        _says(ch, recep, offer.failure, cap=offer.cap)
    else:  # `nothing` e `poor`
        _says(ch, recep, offer.failure or "poor")


def _quote(ch: Creature, recep: Creature, offer: rent_mod.RentOffer, show: bool) -> None:
    """Il conto: elenco degli oggetti (con `offer`), prezzo al giorno e commento sugli oggetti rari."""
    lines: list[str] = []
    if show:
        lines = [ch.t(f"{P}.item", object=item.short_description[:40], cost=cost, rare=ch.t(f"{P}.rare") if rare else "")
                 for item, cost, rare in offer.lines]
    lines.append(ch.t(f"{P}.says", receptionist=recep.short_description,  # type: ignore[attr-defined]
                      text=ch.t(f"{P}.speech.cost", cost=offer.cost)))
    tier = "rare_few" if offer.limited <= 5 else "rare_some" if offer.limited <= 12 else "rare_many" if offer.limited < 18 else "rare_wow"
    lines.append(ch.t(f"{P}.says", receptionist=recep.short_description,  # type: ignore[attr-defined]
                      text=ch.t(f"{P}.speech.{tier}", count=offer.limited)))
    if offer.failure == "poor":
        lines.append(ch.t(f"{P}.says", receptionist=recep.short_description, text=ch.t(f"{P}.speech.poor")))  # type: ignore[attr-defined]
    elif offer.cost == 0 and offer.ok and max_level(ch) >= 51:  # immortale: "Well, since you're a God, I guess it's okay"
        lines.append(ch.t(f"{P}.says", receptionist=recep.short_description, text=ch.t(f"{P}.speech.god")))  # type: ignore[attr-defined]
    ch.tell(*lines)


@command("offer")
def offer_cmd(character: Creature, *_: str) -> None:
    """Il receptionist dice quanto costerebbe custodire il tuo equipaggiamento (con l'elenco degli oggetti).
    usage: offer
    """
    ch = character
    if not isinstance(ch, Character) or (recep := _ready(ch)) is None:
        return
    offer = rent_mod.evaluate(ch)
    if offer.failure in ("refused", "nothing", "limited", "too_many", "monk"):
        _failure(ch, recep, offer)
    else:
        _quote(ch, recep, offer, show=True)
    ch.room.echo(f"{P}.room.bill", exclude=[ch], receptionist=recep.short_description, player=ch.name)  # type: ignore[attr-defined]


@command("rent")
def rent_cmd(character: Creature, *_: str) -> None:
    """Lasci il gioco in pensione: il receptionist custodisce il tuo equipaggiamento (costa al giorno, si paga al rientro).
    usage: rent
    """
    ch = character
    if not isinstance(ch, Character) or ch.player is None:
        return

    if (reason := quit_block(ch)) is not None:  # per esempio durante una sfida non si esce dal gioco
        ch.message(ch.t(reason))
        return
    if (recep := _ready(ch)) is None:
        return
    offer = rent_mod.evaluate(ch)
    if not offer.ok:
        if offer.failure == "poor":
            _quote(ch, recep, offer, show=False)
        else:
            _failure(ch, recep, offer)
        return
    _quote(ch, recep, offer, show=False)
    ch.message(ch.t(f"{P}.renting.player", receptionist=recep.short_description))  # type: ignore[attr-defined]
    ch.room.echo(f"{P}.renting.room", exclude=[ch], receptionist=recep.short_description, player=ch.name)  # type: ignore[attr-defined]
    rent_mod.start(ch, offer)
    ch.player.quitting = True
    ch.player.writer.close()


async def _retire(victim: Character) -> str:
    """`forcerent` su `victim`: se si puo' pagare la pensione parte, poi esce dal gioco. Ritorna la chiave dell'esito."""
    offer = rent_mod.evaluate(victim, receptionist=False)
    if offer.ok:
        rent_mod.start(victim, offer)
    if victim.player is not None:
        victim.player.quitting = True
        victim.player.writer.close()
    else:  # link dead
        await cast(Any, victim.srv).retire_linkdead(victim.name)
    return "rented" if offer.ok else "kept"


@async_command("forcerent")
async def forcerent_cmd(character: Creature, *words: str) -> None:
    """Manda in pensione un giocatore (o tutti i link dead con `alldead`) e lo fa uscire dal gioco.
    usage: forcerent <nome>|alldead
    """
    ch = character
    srv = cast(Any, ch.srv)
    if not words:
        ch.message(ch.t(f"{P}.forcerent.who"))
        return
    if words[0].lower() == "alldead":
        victims = [c for c, _ in list(srv.linkdead.values()) if max_level(c) < max_level(ch)]
        for victim in victims:
            await _retire(victim)
        ch.message(ch.t(f"{P}.forcerent.dead", count=len(victims)))
        return
    victim = next((p.character for p in srv.pcs.values() if getattr(p, "character", None) and p.character.name.lower().startswith(words[0].lower())), None)
    if victim is None:
        victim = next((c for n, (c, _) in srv.linkdead.items() if n.lower().startswith(words[0].lower())), None)
    if victim is None:
        ch.message(ch.t(f"{P}.forcerent.nobody"))
    elif max_level(victim) >= max_level(ch):
        ch.message(ch.t(f"{P}.forcerent.cannot"))
    else:
        outcome = await _retire(victim)
        ch.message(ch.t(f"{P}.forcerent.{outcome}", player=victim.name))
