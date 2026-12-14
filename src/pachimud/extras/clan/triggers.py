"""Condizioni `clan`, `clanlevel` e `milclanlevel` dei trigger (`docs/trigger.md`)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.api import trigger_condition

if TYPE_CHECKING:
    from pachimud.trigger.engine import Ctx


@trigger_condition("clan")
def clan(value: Any, ctx: Ctx, who: Any) -> bool:
    """`clan: sigla`: chi e' guardato e' di quel clan (la sigla del giocatore, o il `clan_id` di un mob); una lista: uno qualunque; `none`: di nessuno."""
    have = str(getattr(who, "clan_id", None) or "").lower()
    return any((have == "" if str(v).lower() == "none" else have == str(v).lower()) for v in (value if isinstance(value, list) else [value]))


def _level(ctx: Ctx, who: Any, value: Any, field: str) -> bool:
    """Il livello sociale o militare di un giocatore (0 se non e' in un clan) rispetta il confronto; un mob non ne ha."""
    from pachimud.trigger.engine import compare  # in funzione: rompe un ciclo di import

    return not getattr(who, "is_mob", True) and compare(value, getattr(who, field, None) or 0)


@trigger_condition("clanlevel")
def clanlevel(value: Any, ctx: Ctx, who: Any) -> bool:
    """`clanlevel: ">= 2"`: il livello sociale nel clan di chi e' guardato (0 senza clan) rispetta il confronto."""
    return _level(ctx, who, value, "clan_social")


@trigger_condition("milclanlevel")
def milclanlevel(value: Any, ctx: Ctx, who: Any) -> bool:
    """`milclanlevel: ">= 1"`: il livello militare nel clan di chi e' guardato (0 senza clan) rispetta il confronto."""
    return _level(ctx, who, value, "clan_military")
