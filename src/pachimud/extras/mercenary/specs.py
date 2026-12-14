"""La spec_proc dell'agenzia dei mercenari (manuale 9.3): `agente_mercenari`."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.api import mob_special
from pachimud.extras.mercenary import service

if TYPE_CHECKING:
    from pachimud.character.creature import Creature


@mob_special("agente_mercenari")
def agente_mercenari(mob: Creature, event: str, **ctx: Any) -> bool:
    """L'agente dell'agenzia: `list` elenca i mercenari (mob con `mercenary`) nella stanza, con classe, razza, livello, allineamento e
    costo orario; `assoldo` e `congedo` sono comandi a parte (`commands.py`)."""
    from pachimud.character.character import Character  # in funzione: rompe un ciclo di import

    who = ctx.get("who")
    if event != "command" or not isinstance(who, Character) or ctx.get("name") != "list":
        return False
    mercs = service.available(who)
    lines = [who.t("mercenary.list.header")]
    lines += [who.t("mercenary.list.line", name=m.short_description, cls=m.class_id or "-", race=m.race_id or "-", level=m.level,
                    align=m.alignment, cost=m.ext["mercenary"].cost) for m in mercs]
    who.tell(*lines if mercs else [who.t("mercenary.list.none")])
    return True
