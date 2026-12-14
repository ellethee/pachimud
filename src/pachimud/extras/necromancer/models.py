"""Tabella `ext_necromancer`: le anime immagazzinate di ogni personaggio."""

from __future__ import annotations

from sqlalchemy.orm import Mapped, mapped_column

from pachimud.database.ext_state import CharacterExt
from pachimud.database.base import Base


class NecromancerState(CharacterExt, Base):
    """Anime del Necromante (manuale 5.2, `souls.py`): non si rigenerano con il riposo."""

    __tablename__ = "ext_necromancer"

    souls: Mapped[int] = mapped_column(default=0, nullable=False)
