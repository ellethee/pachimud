"""Regole della slot machine: rulli, tabella dei premi, jackpot progressivo (in memoria, salvato sul DB), puntata (nessun comando qui)."""

from __future__ import annotations

import asyncio
import logging
import random
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from pachimud import objectives
from pachimud.extras.casino.models import CasinoPool
from pachimud.extras.clan.rewards import spawn

ROOM_SPEC = "casa_da_gioco"
"""Spec di stanza che abilita `play`."""
RNG: random.Random = random.Random()
"""Sorgente dei tiri; i test la sostituiscono con una finta."""
_pool: int | None = None
log = logging.getLogger(__name__)


class Settings(BaseModel):
    """`extension_settings: {casino: {...}}` (tutte facoltative)."""

    model_config = ConfigDict(extra="forbid")

    min_bet: int = Field(default=10, ge=1)
    max_bet: int = Field(default=1000, ge=1)
    jackpot_seed: int = Field(default=500, ge=0)
    """Montepremi di partenza, messo dal banco dopo ogni jackpot (e al riavvio)."""
    jackpot_share: float = Field(default=0.10, ge=0, le=1)
    """Quota di ogni puntata che va nel montepremi."""


def settings(ch: Any) -> Settings:
    """Le impostazioni lette dalla configurazione del server di `ch` (assenti: i valori di serie)."""
    cfg = getattr(getattr(ch, "srv", None), "cfg", None)
    return Settings.model_validate(getattr(cfg, "extension_settings", {}).get("casino", {}))


def table() -> dict[str, Any]:
    """Rulli e premi letti da `slots.yaml`."""
    return yaml.safe_load((Path(__file__).parent / "slots.yaml").read_text(encoding="utf-8"))


def pool(cfg: Settings) -> int:
    """Il montepremi attuale del jackpot (al primo uso e' il seme)."""
    global _pool
    if _pool is None:
        _pool = cfg.jackpot_seed
    return _pool


async def load_pool(srv: Any) -> None:
    """All'avvio: rilegge il montepremi salvato (nessuna riga: si parte dal seme)."""
    global _pool
    async with srv.get_session() as s:
        row = await s.get(CasinoPool, 1)
    _pool = row.pool if row else None


async def _save(srv: Any, value: int) -> None:
    """Scrive il montepremi sul DB (la riga unica si crea alla prima volta)."""
    async with srv.get_session() as s:
        row = await s.get(CasinoPool, 1)
        if row is None:
            s.add(CasinoPool(id=1, pool=value))
        else:
            row.pool = value
        await s.commit()


def _persist(srv: Any, value: int) -> None:
    """Salva il montepremi senza attendere; senza DB o senza ciclo di eventi (test, strumenti) non fa nulla."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:  # nessun ciclo di eventi in corso
        return
    if hasattr(srv, "get_session"):
        spawn(_save(srv, value), "casino: montepremi non salvato")


def reset_pool() -> None:
    """Riporta il montepremi al seme (al prossimo uso)."""
    global _pool
    _pool = None


def spin(rng: random.Random | None = None) -> list[str]:
    """Tre simboli, uno per rullo, estratti secondo i pesi di `slots.yaml`."""
    weights = table()["symbols"]
    return (rng or RNG).choices(list(weights), weights=list(weights.values()), k=3)


def prize(reels: list[str], bet: int, cfg: Settings) -> tuple[int, bool]:
    """`(vincita, jackpot)` per i rulli dati: il montepremi se escono tre simboli jackpot, altrimenti il multiplo della tabella."""
    t = table()
    if reels.count(t["jackpot_symbol"]) == 3:
        return pool(cfg), True
    if reels[0] == reels[1] == reels[2]:
        return bet * t["three_of_a_kind"].get(reels[0], 0), False
    return (bet * t["two_cherries"] if reels.count("cherry") == 2 else 0), False


def play(ch: Any, bet: int, rng: random.Random | None = None) -> tuple[list[str], int, bool]:
    """Una partita: toglie la puntata, ne versa la quota al montepremi, tira, paga. Ritorna `(rulli, vincita, jackpot)`.
    Sul jackpot conta l'obiettivo GAMBLER e il montepremi torna al seme."""
    global _pool
    cfg = settings(ch)
    ch.gold -= bet
    _pool = pool(cfg) + int(bet * cfg.jackpot_share)
    reels = spin(rng)
    won, jackpot = prize(reels, bet, cfg)
    ch.gold += won
    if jackpot:
        _pool = cfg.jackpot_seed
        objectives.add(ch, "jackpots")
    _persist(ch.srv, pool(cfg))
    return reels, won, jackpot


def expected_return(cfg: Settings) -> float:
    """RTP teorico per puntata (premi fissi + quota di jackpot che rientra ai giocatori), calcolato enumerando le 125 combinazioni."""
    import itertools

    t = table()
    w = t["symbols"]
    total = sum(w.values())
    rtp = 0.0
    for r in itertools.product(w, repeat=3):
        p = w[r[0]] * w[r[1]] * w[r[2]] / total**3
        if r.count(t["jackpot_symbol"]) == 3:
            rtp += cfg.jackpot_share  # a regime il montepremi paga in media quanto incassa
            continue
        rtp += p * prize(list(r), 1, cfg)[0]
    return rtp
