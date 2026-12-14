"""Regole pure del mercato: ruoli, punti, bancarella e licenza. Lavorano su un dict `market` salvato
con il personaggio (colonna JSON `market`): nessun accesso a server o DB, cosi' si provano da sole."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from pachimud.object.object import Object

from .schema import MarketProto

MIN_LEVEL = 6
"""Dal livello 6 si puo' usare il mercato (ruolo 1, assegnato in automatico)."""
ROLES: tuple[tuple[int, int], ...] = (
    (6, 0), (11, 700), (16, 1_700), (21, 2_900), (26, 4_400), (31, 6_300), (36, 9_500), (40, 14_500),
)
"""Per ruolo 1-8 (Ricercatore, Raffinatori intagliatore/conciatore/forgiatore, Artigiani gioielliere/pellicciaio/fabbro, Mercante):
livello minimo del personaggio e punti mercato richiesti (tabella 8.5.3)."""
MERCHANT = 8
STALL_LIMIT = 25
"""Oggetti che stanno in una bancarella (8.5.6)."""
LICENCE_DAYS = 15
LICENCE_TRANSACTIONS = 5
"""La licenza di Mercante dura 15 giorni reali e si rinnova con almeno 5 transazioni (8.5.9)."""
KEEP_LIMIT = 5
"""Oggetti da mercante che il Mercante puo' trattenere per se' a licenza (8.5.9)."""
BOARD_HOURS = 4
"""Le inserzioni si azzerano ogni 4 ore reali (8.5.5)."""
PRESTIGE = {"collect": 1, "produce": 2, "trade": 5}
"""Punti prestigio per azione. shortcut: i valori sono nostri, con un solo vincolo: una compravendita pesa piu' di una produzione."""

RAW, PROCESSED, CRAFTED, MERCHANT_GOOD = "raw", "processed", "crafted", "merchant"
_CATEGORY = {"RAW_MATERIAL": RAW, "PROCESSED_MATERIAL": PROCESSED, "CRAFTED": CRAFTED, "MERCHANT": MERCHANT_GOOD}
TYPES = tuple(_CATEGORY)
"""I tipi di oggetto (`object_type`) del mercato."""


def recipe(proto: Any) -> MarketProto | None:
    """Il campo `market:` di un prototipo di oggetto (`proto.ext["market"]`), o `None`."""
    return getattr(proto, "ext", {}).get("market")


def category(item: Object) -> str | None:
    """Categoria di mercato dell'oggetto (`raw`, `processed`, `crafted`, `merchant`) o `None` se non e' del mercato. Un oggetto di
    altro tipo con il campo `market` e' un oggetto finito da mercante."""
    return _CATEGORY.get(item.proto.object_type) or (MERCHANT_GOOD if recipe(item.proto) else None)


def new_state() -> dict[str, Any]:
    """Lo stato di mercato di un personaggio nuovo."""
    return {"points": 0, "prestige": 0, "best": 0, "stall": [], "traded": 0, "kept": 0, "licence": None,
            "stats": {"collected": 0, "produced": 0, "bought": 0, "sold": 0}}


def state_of(market: dict[str, Any]) -> dict[str, Any]:
    """`market` completato con i campi mancanti (in place) e ritornato."""
    for key, value in new_state().items():
        market.setdefault(key, value)
    return market


def role_of(level: int, points: int) -> int:
    """Il ruolo piu' alto (1-8) di cui si hanno livello e punti; 0 sotto il livello 6."""
    return max((i for i, (lv, pm) in enumerate(ROLES, 1) if level >= lv and points >= pm), default=0)


def next_role(level: int, points: int) -> tuple[int, int, int] | None:
    """`(ruolo, punti mancanti, livello minimo)` del prossimo ruolo, o `None` se e' gia' Mercante."""
    role = role_of(level, points)
    if role >= MERCHANT:
        return None
    lv, pm = ROLES[role]
    return role + 1, max(0, pm - points), lv


def licence_suspended(market: dict[str, Any], now: datetime) -> bool:
    """La licenza e' scaduta e non ci sono ancora le 5 transazioni per rinnovarla (solo il Mercante ne ha una)."""
    lic = market.get("licence")
    return bool(lic) and now >= datetime.fromisoformat(lic) + timedelta(days=LICENCE_DAYS) and market["traded"] < LICENCE_TRANSACTIONS


def refresh_licence(market: dict[str, Any], role: int, now: datetime) -> None:
    """Apre la licenza di chi e' Mercante e la rinnova se scaduta con le transazioni fatte: l'albo d'oro registra il prestigio
    raggiunto e prestigio, transazioni e oggetti trattenuti ripartono da zero (8.5.3, 8.5.7). Chi non e' Mercante non ha licenza."""
    if role < MERCHANT:
        return
    lic = market.get("licence")
    if not lic:
        market["licence"] = now.isoformat()
    elif now >= datetime.fromisoformat(lic) + timedelta(days=LICENCE_DAYS) and market["traded"] >= LICENCE_TRANSACTIONS:
        market["best"] = max(market["best"], market["prestige"])
        market.update(prestige=0, traded=0, kept=0, licence=now.isoformat())


def gain(market: dict[str, Any], action: str, points: int) -> None:
    """Accredita i punti mercato e il prestigio di un'azione (`collect`, `produce`, `trade`)."""
    market["points"] += points
    market["prestige"] += PRESTIGE[action]
