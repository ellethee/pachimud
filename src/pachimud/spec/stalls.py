"""La `spec_proc` dei box delle cavalcature (manuale 9.4): `stalliere`.

Ascolta i comandi del giocatore nella sua stanza: `list` mostra cosa c'e' in vendita, `buy` (`compro`) compra una cavalcatura
personale. Aperti sempre, h24. (L'agenzia dei mercenari e' l'estensione `pachimud.extras.mercenary`.)"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.spec.registry import mob_special
from pachimud.mount import personal

if TYPE_CHECKING:
    from pachimud.character.creature import Creature


@mob_special("stalliere")
def stalliere(mob: Creature, event: str, **ctx: Any) -> bool:
    """Lo stalliere (`stable:`): `list` elenca le cavalcature personali in vendita e `buy <nome>` ne compra una (`mount/personal.py`)."""
    from pachimud.character.character import Character  # in funzione: rompe un ciclo di import

    who, name = ctx.get("who"), ctx.get("name")
    stable = getattr(mob, "stable", None)
    if event != "command" or stable is None or not isinstance(who, Character) or name not in ("list", "buy"):
        return False
    P = "mounts.stable"
    if (why := personal.refusal(who, stable)) is not None:
        who.message(who.t(f"{P}.{why}", ride=stable.min_ride))
        return True
    if name == "list":
        lines = [who.t(f"{P}.header")]
        for item in stable.mounts:
            proto = who.srv.mob_manager.mobs_protos.get(item.mob)  # type: ignore[union-attr]
            lines.append(who.t(f"{P}.line", name=proto.short_description if proto else item.mob, level=proto.level if proto else 0,
                               price=item.price))
        who.tell(*lines)
        return True
    args = ctx.get("args") or []
    item = personal.find_mount(stable, args[0], who.srv) if args else None
    if item is None:
        who.message(who.t(f"{P}.no_such"))
        return True
    outcome = personal.buy(who, stable, item)
    proto = who.srv.mob_manager.mobs_protos.get(item.mob)  # type: ignore[union-attr]
    who.message(who.t(f"{P}.{outcome}", name=proto.short_description if proto else item.mob, price=item.price, max=personal.MAX_OWNED))
    return True
