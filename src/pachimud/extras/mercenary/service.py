"""Le regole dei mercenari (manuale 9.3): l'agenzia, l'ingaggio (`assoldo`), la paga a ogni ora-mud e il congedo (`congedo`).

Un mercenario e' un mob dell'agenzia (campo `mercenary:`) che, assoldato, diventa un seguace del giocatore (fascino che non scade, nel
gruppo) e riceve gli ordini come ogni seguace. Serve il mob `agente_mercenari` nella stanza. Si paga subito la prima ora piu' la tassa di
assoldo (2 ore); poi a ogni ora-mud il costo orario, finche' ci sono i soldi e per al massimo 100 ore. Stato in `Mob.ext["mercenary_hired"]` (il costo orario del prototipo in `Mob.ext["mercenary"]`)."""

from __future__ import annotations

import random
from itertools import cycle, islice
from math import ceil
from typing import TYPE_CHECKING, Any

from pachimud.api import apply_affect
from pachimud.character.category import CATEGORIES, average_level, category  # noqa: F401 - `category` e' riesportata ai test
from pachimud.mob.extract import extract_mob
from pachimud.extras.mercenary.schema import MercenaryProto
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
GENERATED = "mercenary_generated"
"""Chiave di `Mob.ext` dei mercenari nati dalla rotazione dell'agenzia (non assoldati, a fine turno se ne vanno)."""
AGENCY_HOURS = "agency_hours"
"""Chiave di `Mob.ext` dell'agente: ore-mud passate dall'ultima rotazione (il campo `agency:` e' in `Mob.ext["agency"]`)."""
MAX_LEVEL = 70
OBJECTIVE_HOURS = 30
"""COMMITTENTE: ore-mud di servizio del mercenario per contare l'assoldo. shortcut: l'esperienza del mercenario e il livello adepto non si controllano."""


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


def list_lines(who: Creature) -> list[str]:
    """Le righe dei mercenari disponibili nella stanza di `who` (intestazione compresa), o l'avviso che non ce ne sono."""
    mercs = available(who)
    lines = [who.t("mercenary.list.header")]
    lines += [who.t("mercenary.list.line", name=m.short_description, cls=m.class_id or "-", race=m.race_id or "-", level=m.level,
                    align=m.alignment, cost=m.ext["mercenary"].cost) for m in mercs]
    return lines if mercs else [who.t("mercenary.list.none")]


def own_lines(who: Creature) -> list[str]:
    """Le righe dei mercenari assoldati da `who`: livello, costo orario e ore di servizio rimaste."""
    mine = hired_by(who)
    if not mine:
        return [who.t("mercenary.mine.none")]
    return [who.t("mercenary.mine.header")] + [
        who.t("mercenary.mine.line", name=m.short_description, level=m.level, cost=m.ext[HIRED]["cost"], left=MAX_HOURS - m.ext[HIRED]["hours"]) for m in mine]


def top_level(srv: Any) -> int:
    """La media dei livelli del giocatore piu' forte collegato (0 se non c'e' nessuno)."""
    return max((average_level(p.character) for p in list(getattr(srv, "pcs", {}).values()) if getattr(p, "character", None) is not None), default=0)


def rotate(srv: Any, agent: Mob) -> int:
    """Sostituisce i mercenari generati non assoldati dell'agenzia di `agent` con `slots` nuovi, presi a caso dal `pool`: livello del giocatore
    piu' forte collegato piu' `level_bonus`, costo orario `cost_per_level` per livello. Ritorna quanti ne ha messi (0 se non c'e' nessuno online)."""
    proto, top = agent.ext["agency"], top_level(srv)
    if top == 0:
        return 0
    for old in [m for m in agent.room.characters_present if getattr(m, "ext", {}).get(GENERATED) and not hired_state(m)]:
        extract_mob(old)  # type: ignore[arg-type]
    level, made = min(MAX_LEVEL, top + proto.level_bonus), 0
    for vnum in islice(cycle(random.sample(proto.pool, len(proto.pool))), proto.slots + len(proto.pool)):  # un vnum inesistente non toglie un posto
        if made == proto.slots:
            break
        mob = srv.mob_manager.get_new_instance(vnum)
        if mob is None:
            continue
        mob.level = level
        mob.ext["mercenary"], mob.ext[GENERATED] = MercenaryProto(cost=level * proto.cost_per_level), True
        mob.flags[:] = [f for f in mob.flags if f.upper() not in ("AGGRESSIVE", "SENTINEL")] + ["sentinel"]
        agent.room.enter(mob)
        made += 1
    return made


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
    for agent in [m for m in list(srv.mobs.values()) if getattr(m, "ext", {}).get("agency") and not m.is_dead]:
        hours = agent.ext.get(AGENCY_HOURS, 0)
        if hours % agent.ext["agency"].rotate_hours == 0 and rotate(srv, agent) == 0:
            continue  # nessuno collegato (o pool senza mob): si riprova all'ora dopo
        agent.ext[AGENCY_HOURS] = hours + 1
    owners = {getattr(p, "character", None) and p.character.name: p.character for p in list(srv.pcs.values())}
    for mob in [m for m in list(srv.mobs.values()) if hired_state(m) and not m.is_dead]:
        state = hired_state(mob)
        assert state is not None
        owner = owners.get(state["owner"])
        state["hours"] += 1
        if state["hours"] == OBJECTIVE_HOURS and owner is not None:
            from pachimud import objectives  # in funzione: rompe un ciclo di import

            objectives.add(owner, "mercenary_hires")  # COMMITTENTE
        if owner is None:
            dismiss(mob)
        elif state["hours"] >= MAX_HOURS:
            dismiss(mob, "expired")
        elif owner.gold < state["cost"]:
            dismiss(mob, "no_money")
        else:
            owner.gold -= state["cost"]
