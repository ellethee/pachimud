"""Le regole della consapevolezza del drago.

Scelte inventate: serve aver ucciso almeno un drago (mob di razza `dragon`), si studia da un saggio (`saggio_dei_draghi`) pagando
`FEE` monete, una volta sola; da consapevoli i soffi fanno il `REDUCTION`% di danno in meno."""

from __future__ import annotations

from typing import Any

from pachimud import objectives
from pachimud.api import breath_resistance, breath_warning, on_event
from pachimud.fight.responsible import responsible

"""Razza dei mob che contano come draghi."""
FEE = 5000
"""Monete da pagare al saggio."""
REDUCTION = 40
"""Percentuale di danno dei soffi tolta a chi e' consapevole."""
SLAIN_NEEDED = 1
"""Draghi da aver ucciso prima di poter studiare."""

GROUP = "dragonlore"
P = f"commands.{GROUP}"
"""Prefisso delle chiavi dei testi."""


def on_kill(killer: Any, victim: Any) -> None:
    """Conta i draghi uccisi da chi risponde dell'uccisione."""
    who = responsible(killer)
    if who is not None and getattr(who, "ext", None) is not None and getattr(getattr(victim, "race_def", None), "dragon", False) and "dragonlore" in who.ext:
        who.ext["dragonlore"].slain += 1


def is_aware(ch: Any) -> bool:
    """`ch` ha la consapevolezza del drago."""
    ext = getattr(ch, "ext", None)
    return bool(ext and "dragonlore" in ext and ext["dragonlore"].aware)


def learn(ch: Any) -> str:
    """Prova ad acquisire la consapevolezza: ritorna `ok`, `already`, `no_kill` o `no_gold`."""
    row = ch.ext["dragonlore"]
    if row.aware:
        return "already"
    if row.slain < SLAIN_NEEDED:
        return "no_kill"
    if ch.gold < FEE:
        return "no_gold"
    ch.gold -= FEE
    row.aware = True
    objectives.once(ch, "dragon_awareness")  # ALITO PESANTE
    return "ok"


def resistance(victim: Any, kind: str) -> int:
    """Regola di `breath_resistance`: i consapevoli resistono ai soffi."""
    return REDUCTION if is_aware(victim) else 0


def warn(breather: Any, victim: Any) -> None:
    """Regola di `breath_warning`: chi ha la consapevolezza riconosce il soffio che sta per arrivare."""
    if is_aware(victim) and hasattr(victim, "tell"):
        victim.tell(victim.t(f"{P}.warning", name=breather.name))


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    on_event("kill", on_kill)
    breath_resistance(resistance)
    breath_warning(warn)
