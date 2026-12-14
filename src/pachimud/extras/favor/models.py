"""Tabella `ext_favor`: la divinita' servita e il favore di ogni personaggio."""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from pachimud.database.base import Base
from pachimud.database.ext_state import CharacterExt


class FavorState(CharacterExt, Base):
    """Divinita' servita (`""` = nessuna), favore (`-1000..1000`) e istante dell'ultima offerta (secondi, per l'attesa tra due offerte)."""

    __tablename__ = "ext_favor"

    deity: Mapped[str] = mapped_column(sa.String(40), default="", nullable=False)
    favor: Mapped[int] = mapped_column(default=0, nullable=False)
    offered_at: Mapped[float] = mapped_column(default=0.0, nullable=False)
