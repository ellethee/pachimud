"""Le regole dei mercenari (manuale 9.3): l'agenzia, l'ingaggio (`assoldo`), la paga a ogni ora-mud e il congedo (`congedo`).

Un mercenario e' un mob dell'agenzia (campo `mercenary:`) che, assoldato, diventa un seguace del giocatore (fascino che non scade, nel
gruppo) e riceve gli ordini come ogni seguace. Serve il mob `agente_mercenari` nella stanza. Si paga subito la prima ora piu' la tassa di
assoldo (2 ore); poi a ogni ora-mud il costo orario, finche' ci sono i soldi e per al massimo 100 ore. Stato in `Mob.ext["mercenary_hired"]` (il costo orario del prototipo in `Mob.ext["mercenary"]`)."""

from __future__ import annotations

from math import ceil
from typing import TYPE_CHECKING, Any

from pachimud.api import apply_affect
from pachimud.character.category import CATEGORIES, category  # noqa: F401 - `category` e' riesportata ai test
from pachimud.mob.extract import extract_mob
from pachimud.skill.followers import tables

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.mob.mob import Mob

P = "mercenary"
MAX_HOURS = 100
"""Ore-mud di servizio al massimo."""
TAX_HOURS = 2
"""La tassa di assoldo all'agenzia, in ore di servizio del mercenario (una tantum)."""
MAX_ONLINE = 5
"""Si assolda solo se i giocatori collegati della propria categoria sono al massimo tanti."""
HIRED = "mercenary_hired"
"""Chiave di `Mob.ext` con lo stato di un mercenario assoldato: `{"owner": nome, "hours": ore gia' passate, "cost": costo orario}`."""


def online_same_category(ch: Creature) -> int:
    """Quanti giocatori collegati (lui compreso) sono della sua stessa categoria."""
    mine = category(ch)
    return sum(1 for p in list(getattr(ch.srv, "pcs", {}).values()) if getattr(p, "character", None) is not None
               and category(p.character) == mine)


def max_mercenaries(ch: Creature) -> int:
    """Quanti se ne assoldano insieme: meta' dei seguaci che il Carisma permette, per eccesso, almeno 2 (un solo seguace, un solo mercenario)."""

    followers = tables(ch).followers(ch.charisma)
    return 1 if followers <= 1 else max(2, ceil(followers / 2))


def hired_state(mob: Any) -> dict[str, Any] | None:
    """Lo stato di assoldo del mob (`None` se non e' un mercenario assoldato)."""
    return getattr(mob, "ext", {}).get(HIRED)


def hired_by(ch: Creature) -> list[Mob]:
    """I mercenari assoldati da `ch`."""
    return [f for f in ch.followers if hired_state(f)]  # type: ignore[misc]


def agent_in_room(ch: Creature) -> Creature | None:
    """L'agente dell'agenzia nella stanza di `ch`."""
    return next((m for m in ch.room.characters_present if getattr(m, "spec", None) == "agente_mercenari"), None)


def available(ch: Creature) -> list[Mob]:
    """I mercenari ancora in agenzia nella stanza di `ch`."""
    return [m for m in ch.room.characters_present if m is not ch and getattr(m, "ext", {}).get("mercenary") and not hired_state(m)]  # type: ignore[misc]


def hire_cost(mob: Mob) -> int:
    """Quanto si paga subito: la prima ora piu' la tassa di assoldo."""
    return mob.ext["mercenary"].cost * (1 + TAX_HOURS)


def hire(ch: Creature, word: str) -> str:
    """Assolda il mercenario `word`: ritorna la chiave dell'esito (`hired` o un rifiuto)."""

    if agent_in_room(ch) is None:
        return "no_agency"
    if online_same_category(ch) > MAX_ONLINE:
        return "too_many_players"
    mob = next((m for m in available(ch) if any(k.startswith(word.lower()) for k in m.keywords.lower().split())), None)
    if mob is None:
        return "no_such"
    if len(hired_by(ch)) >= max_mercenaries(ch):
        return "too_many"
    if ch.gold < hire_cost(mob):
        return "no_money"
    ch.gold -= hire_cost(mob)
    mob.ext[HIRED] = {"owner": ch.name, "hours": 0, "cost": mob.ext["mercenary"].cost}
    mob.flags[:] = [f for f in mob.flags if f.upper() not in ("AGGRESSIVE", "SENTINEL")] + ["sentinel"]
    mob.follow(ch)  # type: ignore[arg-type]
    apply_affect(mob, "CHARM", 1_000_000, {})
    mob.grouped = ch.grouped = True
    return "hired"


def dismiss(mob: Mob, reason: str | None = None) -> None:
    """Il mercenario se ne va: smette di seguire ed esce dal gioco (con un messaggio al padrone se c'e' `reason`)."""
    owner = mob.following
    if owner is not None and reason:
        owner.message(owner.t(f"{P}.left.{reason}", name=mob.short_description))
    if not mob.room.is_void:
        mob.room.echo(f"{P}.leaves", exclude=[mob], name=mob.short_description)
    extract_mob(mob)


def hour(srv: Any) -> None:
    """Un'ora-mud: ogni mercenario assoldato costa un'altra ora al padrone; se il padrone e' uscito, non ha piu' soldi o sono
    passate 100 ore, se ne va."""
    owners = {getattr(p, "character", None) and p.character.name: p.character for p in list(srv.pcs.values())}
    for mob in [m for m in list(srv.mobs.values()) if hired_state(m) and not m.is_dead]:
        state = hired_state(mob)
        assert state is not None
        owner = owners.get(state["owner"])
        state["hours"] += 1
        if owner is None:
            dismiss(mob)
        elif state["hours"] >= MAX_HOURS:
            dismiss(mob, "expired")
        elif owner.gold < state["cost"]:
            dismiss(mob, "no_money")
        else:
            owner.gold -= state["cost"]
