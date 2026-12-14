"""Tabelle dei messaggi delle bacheche e della posta fra giocatori."""

from datetime import UTC, datetime

from sqlalchemy import Text
from sqlalchemy.orm import Mapped, mapped_column

from pachimud.database.base import Base
from pachimud.database.sa_helpers import UTCDateTime


class BoardMessage(Base):
    """Un messaggio su una bacheca; l'ordine (il numero che si legge con `read <n>`) e' quello dell'`id`."""

    __tablename__ = "board_message"

    id: Mapped[int] = mapped_column(primary_key=True)
    board_id: Mapped[str] = mapped_column(index=True, nullable=False)
    author: Mapped[str] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=lambda: datetime.now(UTC))


class MailMessage(Base):
    """Una lettera in attesa all'ufficio postale; si cancella quando il destinatario la ritira."""

    __tablename__ = "mail_message"

    id: Mapped[int] = mapped_column(primary_key=True)
    recipient: Mapped[str] = mapped_column(index=True, nullable=False)
    """Nome del destinatario in minuscolo."""
    sender: Mapped[str] = mapped_column(nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=lambda: datetime.now(UTC))
