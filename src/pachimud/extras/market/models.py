"""Tabella `ext_market`: il mercato di ogni personaggio."""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from pachimud.database.base import Base
from pachimud.database.ext_state import CharacterExt


def _default() -> dict[str, Any]:
    """Lo stato di un personaggio nuovo (`rules.new_state`; import qui: i modelli si caricano prima del resto del gioco)."""
    from pachimud.extras.market.rules import new_state

    return new_state()


class MarketState(CharacterExt, Base):
    """Mercato (`rules.py`): punti mercato, prestigio, albo d'oro, bancarella (oggetti in JSON), licenza e statistiche."""

    __tablename__ = "ext_market"

    data: Mapped[dict[str, Any]] = mapped_column(sa.JSON, default=_default, nullable=False)
