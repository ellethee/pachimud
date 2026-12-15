"""Avanzamento degli obiettivi di profilo (manuale 12): i contatori stanno sull'account (`Account.objectives`), non sul personaggio,
perche' contano le azioni di tutti i personaggi del profilo. `add` e `once` li fanno avanzare e completano gli obiettivi arrivati al
traguardo; le modifiche si salvano sul DB al giro di salvataggio (`flush`). Le azioni in arena non contano, salvo la vittoria in sfida.

Al completamento il personaggio che lo raggiunge riceve la ricompensa del catalogo (`reward`: oro, punti quest, pratiche), una volta sola
per profilo; l'obiettivo si segna completato con la data."""

from __future__ import annotations

import logging
import time
from typing import Any

from pachimud.objectives.catalog import BY_COUNTER, OBJECTIVES, Objective
from pachimud.zone.room.flag_helpers import room_has_flag
from pachimud.account.models import Account
from sqlalchemy import update
from pachimud.server.instance import get_server

log = logging.getLogger(__name__)
DIRTY: dict[int, Any] = {}
"""Gli account con modifiche da salvare: id -> account."""


def account_of(ch: Any) -> Any | None:
    """L'account del profilo del personaggio (`None` fuori dal gioco vero, es. nei test o per un mob)."""
    return getattr(getattr(ch, "player", None), "account", None)


def data(account: Any) -> dict[str, Any]:
    """I dati degli obiettivi dell'account, con le chiavi che servono."""
    if account.objectives is None:
        account.objectives = {}
    for key in ("counters", "seen", "done"):
        account.objectives.setdefault(key, {})
    return account.objectives


def value(account: Any, objective: Objective) -> int:
    """L'avanzamento attuale di un obiettivo (0 se non si misura)."""
    return data(account)["counters"].get(objective.counter, 0) if objective.counter else 0


def level(objective: Objective, current: int) -> int:
    """Il livello raggiunto (0..5). Il manuale non da' i livelli intermedi: si conosce solo il traguardo, che vale il livello V."""
    return 5 if objective.target is not None and current >= objective.target else 0


def _mark(account: Any) -> None:
    """Segna l'account da salvare."""
    DIRTY[account.id] = account


def _check(ch: Any, account: Any, counter: str) -> None:
    """Completa gli obiettivi di `counter` che hanno raggiunto il traguardo e ne avvisa il giocatore."""
    for obj in BY_COUNTER.get(counter, []):
        if obj.target is not None and obj.id not in data(account)["done"] and value(account, obj) >= obj.target:
            data(account)["done"][obj.id] = time.strftime("%Y-%m-%d")
            ch.message(ch.t("objectives.completed", name=ch.t(f"objectives.items.{obj.id}.name")))
            _reward(ch, obj)


def _reward(ch: Any, obj: Objective) -> None:
    """Dà a `ch` la ricompensa dell'obiettivo `obj` e glielo dice."""
    if not obj.reward:
        return
    parts = []
    for key, attr in (("gold", "gold"), ("quest_points", "quest_points"), ("practices", "practices")):
        if amount := obj.reward.get(key, 0):
            setattr(ch, attr, getattr(ch, attr) + amount)
            parts.append(f"{amount} {ch.t(f'objectives.reward_names.{key}')}")
    ch.message(ch.t("objectives.reward", rewards=", ".join(parts)))


def add(ch: Any, counter: str, amount: int = 1, *, arena_ok: bool = False) -> None:
    """Fa avanzare `counter` del profilo di `ch` di `amount`. Non conta in una stanza `ARENA` (salvo `arena_ok`)."""
    account = account_of(ch)
    if account is None or amount <= 0 or (not arena_ok and room_has_flag(getattr(ch, "room", None), "ARENA")):
        return
    counters = data(account)["counters"]
    counters[counter] = counters.get(counter, 0) + amount
    _mark(account)
    _check(ch, account, counter)


def once(ch: Any, counter: str, key: str | None = None) -> None:
    """Conta una sola volta per `counter` la chiave `key` (di default il nome di `ch`: un personaggio che arriva al livello adepto)."""
    account = account_of(ch)
    if account is None:
        return
    seen = data(account)["seen"].setdefault(counter, [])
    key = ch.name if key is None else key
    if key not in seen:
        seen.append(key)
        add(ch, counter, arena_ok=True)


def tracked() -> list[Objective]:
    """Gli obiettivi che il gioco sa gia' misurare."""
    return [o for o in OBJECTIVES if o.counter]


async def flush() -> list[str]:
    """Salva sul DB gli account cambiati (chiamata dal giro di salvataggio); ritorna i nomi di quelli non salvati, che restano da
    salvare."""

    pending = dict(DIRTY)
    DIRTY.clear()
    failed: list[str] = []
    for account_id, account in pending.items():
        try:
            async with get_server().get_session() as session:
                await session.execute(update(Account).where(Account.id == account_id).values(objectives=account.objectives))
                await session.commit()
        except Exception:
            log.exception("obiettivi: salvataggio fallito per l'account %s", account_id)
            DIRTY[account_id] = account
            failed.append(str(getattr(account, "username", account_id)))
        except BaseException:  # annullato (arresto): restano tutti da salvare, l'arresto li riscrive
            DIRTY.update(pending)
            raise
    return failed
