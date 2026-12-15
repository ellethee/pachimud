"""Condizioni `isfavorpc` e `isfavorprofile` e azione `mpfavor` dei trigger (`docs/favori.md`)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.api import trigger_action, trigger_condition
from pachimud.common.helpers.numbers import is_int
from pachimud.character.character import Character
from pachimud.extras.favor import service as favor

if TYPE_CHECKING:
    from pachimud.trigger.engine import Ctx


@trigger_condition("isfavorpc")
def isfavorpc(value: Any, ctx: Ctx, who: Any) -> bool:
    """`isfavorpc: "> 50"`: il favore di chi e' guardato (un giocatore con una divinita') rispetta il confronto; senza divinita' il favore e' 0."""
    from pachimud.trigger.engine import compare  # in funzione: rompe un ciclo di import

    return isinstance(who, Character) and who.player is not None and compare(value, favor.favor_of(who))


@trigger_condition("isfavorprofile")
def isfavorprofile(value: Any, ctx: Ctx, who: Any) -> bool:
    """`isfavorprofile: <id>`: chi e' guardato serve quella divinita' (una lista: una qualunque; `none`: nessuna)."""
    if not isinstance(who, Character) or who.player is None:
        return False
    served = who.ext["favor"].deity
    return any((served == "" if str(v).lower() == "none" else served == str(v).lower()) for v in (value if isinstance(value, list) else [value]))


@trigger_action("mpfavor")
def mpfavor(args: list[str], ctx: Ctx) -> bool | None:
    """`mpfavor <chi> <n>`: cambia di `n` (anche negativo) il favore del giocatore collegato `<chi>`; senza divinita' non fa nulla."""
    if len(args) < 2 or not is_int(args[1]):
        return None
    srv = ctx.srv or ctx.owner.srv
    ch = next((p.character for p in srv.pcs.values() if getattr(p, "character", None) and p.character.name.lower() == args[0].lower()), None)
    if ch is not None:
        favor.change(ch, int(args[1]))
    return None
