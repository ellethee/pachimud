"""Regole bancarie: costo e limite giornaliero degli accrediti.

`bank_cap` (tetto del conto) sta in `command/bank.py`; qui ci sono solo costo e limite degli accrediti."""

from datetime import UTC, datetime

DAILY_TRANSFERS = 5
"""Accrediti al giorno reale per personaggio. shortcut: se ne potrebbero permettere fino a 15 con bonus (obiettivo BANCARIO, rune) che
qui non esistono; quando ci saranno, il limite diventa una proprieta' del personaggio."""

FEE_BRACKETS: tuple[tuple[int | None, int, int], ...] = (
    (5_000, 0, 0),
    (100_000, 2, 1),
    (5_000_000, 4, 3),
    (7_000_000, 6, 4),
    (10_000_000, 7, 4),
    (None, 8, 5),
)
"""Tabella: `(importo massimo dello scaglione, % stesso profilo, % altro profilo)`; `None` = senza limite.
Lo scaglione e' quello dell'importo intero (non e' una tassazione progressiva): 100.000 monete costano il 2%."""


def transfer_fee(amount: int, same_profile: bool) -> int:
    """Le monete trattenute su un accredito di `amount` (arrotondate per difetto); `same_profile`: beneficiario dello stesso account."""
    for limit, same, other in FEE_BRACKETS:
        if limit is None or amount <= limit:
            return amount * (same if same_profile else other) // 100
    return 0  # irraggiungibile: l'ultimo scaglione non ha limite


def today() -> str:
    """Il giorno reale (UTC) come `AAAA-MM-GG`."""
    return datetime.now(UTC).date().isoformat()


def transfers_left(day: str, count: int, now: str | None = None) -> int:
    """Quanti accrediti restano oggi a chi ne ha fatti `count` nel giorno `day`."""
    return DAILY_TRANSFERS if day != (now or today()) else max(0, DAILY_TRANSFERS - count)
