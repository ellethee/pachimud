"""Una condizione e un'azione di trigger scritte in Python, usate dai trigger YAML della zona (`mobs.yaml`, il vecchio marinaio)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.api import trigger_action, trigger_condition

if TYPE_CHECKING:
    from pachimud.trigger.engine import Ctx


@trigger_condition("bardo_esperto")
def bardo_esperto(value: Any, ctx: Ctx, who: Any) -> bool:
    """`if: {bardo_esperto: 5}`: chi parla ha almeno il livello 5 da bardo (`who` e' `$n`, o il mob con `who: i`)."""
    return who is not None and getattr(who, "levels", {}).get("bardo", 0) >= int(value)


@trigger_action("eco")
def eco(args: list[str], ctx: Ctx) -> bool:
    """Azione `eco <testo>`: chi ha causato l'evento (`$n`) sente l'eco del fiordo ripetere il testo."""
    if ctx.actor is not None:
        ctx.actor.message(ctx.actor.t("pacco_esempio.eco", text=" ".join(args)))
    return True
