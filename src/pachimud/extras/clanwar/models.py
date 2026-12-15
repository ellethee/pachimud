"""La tabella delle guerre di clan: dichiarazione, orari, punteggio e stato."""

from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from pachimud.database.base import Base
from pachimud.database.sa_helpers import UTCDateTime


class ClanWar(Base):
    """Una guerra tra due clan (sigle in minuscolo, senza chiave esterna: la storia resta anche se un clan viene sciolto)."""

    __tablename__ = "clan_war"

    id: Mapped[int] = mapped_column(primary_key=True)
    host: Mapped[str] = mapped_column(index=True, nullable=False)
    """Il clan che dichiara."""
    guest: Mapped[str] = mapped_column(index=True, nullable=False)
    state: Mapped[str] = mapped_column(index=True, default="offer", nullable=False)
    """`offer`, `scheduled`, `active`, `ended`, `refused`, `expired`."""
    declared_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=lambda: datetime.now(UTC))
    start_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    end_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None, nullable=True)
    score_host: Mapped[int] = mapped_column(default=0, nullable=False)
    score_guest: Mapped[int] = mapped_column(default=0, nullable=False)
    kills: Mapped[dict[str, int]] = mapped_column(sa.JSON, default=dict, server_default="{}", nullable=False)
    """Le uccisioni di ogni giocatore (nome) in questa guerra."""
