"""Tabella `ext_runes`: le rune di ogni personaggio (una riga solo per chi ne ha mai avute)."""

from __future__ import annotations

from sqlalchemy.orm import Mapped, mapped_column

from pachimud.database.ext_state import CharacterExt
from pachimud.database.base import Base


class RunesState(CharacterExt, Base):
    """Rune accumulate (manuale 10.1.3): punti di merito che gli Immortali assegnano e che si spendono per potenziare personaggio e oggetti."""

    __tablename__ = "ext_runes"

    runes: Mapped[int] = mapped_column(default=0, nullable=False)
