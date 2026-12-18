"""Regole bancarie: costo e limite giornaliero degli accrediti.

`bank_cap` (tetto del conto) sta in `command/bank.py`; qui ci sono solo costo e limite degli accrediti."""

from datetime import UTC, datetime

from pachimud.config.balance import balance


def transfer_fee(amount: int, same_profile: bool) -> int:
    """Le monete trattenute su un accredito di `amount` (arrotondate per difetto); `same_profile`: beneficiario dello stesso account."""
    return amount * balance.bank_fee_percent(amount, same_profile) // 100


def today() -> str:
    """Il giorno reale (UTC) come `AAAA-MM-GG`."""
    return datetime.now(UTC).date().isoformat()


def transfers_left(day: str, count: int, now: str | None = None) -> int:
    """Quanti accrediti restano oggi a chi ne ha fatti `count` nel giorno `day`."""
    return balance.bank.daily_transfers if day != (now or today()) else max(0, balance.bank.daily_transfers - count)
