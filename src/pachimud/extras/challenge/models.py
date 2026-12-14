"""Tabella `ext_challenge`: vittorie, sconfitte e punti-sfida di ogni personaggio."""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from pachimud.database.base import Base
from pachimud.database.ext_state import CharacterExt


class ChallengeState(CharacterExt, Base):
    """Sfide (`service.py`): `{"wins": n, "losses": n, "points": n}`."""

    __tablename__ = "ext_challenge"

    data: Mapped[dict[str, Any]] = mapped_column(sa.JSON, default=lambda: {"wins": 0, "losses": 0, "points": 0}, nullable=False)
