"""Tabella `ext_invasion`: gli scalpi degli invasori di ogni personaggio."""

from __future__ import annotations

from sqlalchemy.orm import Mapped, mapped_column

from pachimud.database.base import Base
from pachimud.database.ext_state import CharacterExt


class InvasionState(CharacterExt, Base):
    """Scalpi (manuale 9.9, `service.py`) e partecipazione alle invasioni."""

    __tablename__ = "ext_invasion"

    scalps: Mapped[int] = mapped_column(default=0, nullable=False)
    """Scalpi interi, al massimo 10.000."""
    scalp_fraction: Mapped[float] = mapped_column(default=0.0, nullable=False)
    """Rimanenza di scalpo (< 1) da sommare alla prossima invasione."""
    scalps_total: Mapped[int] = mapped_column(default=0, nullable=False)
    """Scalpi ottenuti in tutto."""
    invasions_joined: Mapped[int] = mapped_column(default=0, nullable=False)
    """Invasioni a cui ha partecipato."""
