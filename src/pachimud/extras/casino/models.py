"""Tabella `ext_casino`: il montepremi del jackpot (una sola riga, `id` 1)."""

from __future__ import annotations

from pachimud.database.base import Base
from sqlalchemy.orm import Mapped, mapped_column


class CasinoPool(Base):
    """Il montepremi progressivo, unico per tutte le stanze: sopravvive al riavvio del server."""

    __tablename__ = "ext_casino"

    id: Mapped[int] = mapped_column(primary_key=True)
    pool: Mapped[int] = mapped_column(default=0, nullable=False)
