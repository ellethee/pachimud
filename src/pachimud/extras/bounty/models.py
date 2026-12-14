"""Tabella `ext_bounty`: le taglie di ogni personaggio."""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from pachimud.database.base import Base
from pachimud.database.ext_state import CharacterExt


class BountyState(CharacterExt, Base):
    """Taglie (`service.py`): `{"hunters": [{"id": n, "vnum": mob, "amount": monete, "victim": nome}], "cleared": n}`."""

    __tablename__ = "ext_bounty"

    data: Mapped[dict[str, Any]] = mapped_column(sa.JSON, default=lambda: {"hunters": [], "cleared": 0}, nullable=False)
