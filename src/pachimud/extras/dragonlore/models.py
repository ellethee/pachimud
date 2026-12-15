"""Tabella `ext_dragonlore`: draghi uccisi e consapevolezza acquisita."""

from __future__ import annotations

from pachimud.database.base import Base
from pachimud.database.ext_state import CharacterExt
from sqlalchemy.orm import Mapped, mapped_column


class DragonLoreState(CharacterExt, Base):
    """`slain` draghi uccisi e `aware` (la consapevolezza del drago, acquisita una volta per sempre)."""

    __tablename__ = "ext_dragonlore"

    slain: Mapped[int] = mapped_column(default=0, nullable=False)
    aware: Mapped[bool] = mapped_column(default=False, nullable=False)
