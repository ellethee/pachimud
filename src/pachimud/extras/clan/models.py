"""Tabelle dei clan: il clan, i suoi membri (livello sociale e militare) e il diario."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from pachimud.database.base import Base
from pachimud.database.sa_helpers import UTCDateTime


class Clan(Base):
    """Un clan. `tag` e' la sigla che si legge con `cllista` e si usa nei comandi (maiuscole ignorate)."""

    __tablename__ = "clan"

    id: Mapped[int] = mapped_column(primary_key=True)
    tag: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    """Sigla in minuscolo."""
    name: Mapped[str] = mapped_column(nullable=False)
    glory: Mapped[int] = mapped_column(default=0, nullable=False)
    """Punti Gloria (mai negativi)."""
    glory_record: Mapped[int] = mapped_column(default=0, nullable=False)
    """Gloria record (storico)."""
    xp_bank: Mapped[int] = mapped_column(default=0, nullable=False)
    """Banca dei punti esperienza di clan (8.4.10): ancora senza comandi, serve la fortezza."""
    shout: Mapped[str] = mapped_column(default="", nullable=False)
    """Urlo di clan impostato dal Capoclan (`clurlo imposta`)."""
    titles: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    """Titoli per livello: `{"social": {"2": "Consigliere"}, "military": {...}}`."""
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=lambda: datetime.now(UTC))


class ClanMember(Base):
    """L'appartenenza di un personaggio a un clan (al massimo una per personaggio)."""

    __tablename__ = "clan_member"

    id: Mapped[int] = mapped_column(primary_key=True)
    clan_id: Mapped[int] = mapped_column(ForeignKey("clan.id", ondelete="CASCADE"), index=True, nullable=False)
    name_key: Mapped[str] = mapped_column(unique=True, nullable=False)
    """Nome del personaggio in minuscolo."""
    name: Mapped[str] = mapped_column(nullable=False)
    account_id: Mapped[int | None] = mapped_column(default=None, nullable=True)
    social_level: Mapped[int] = mapped_column(default=10, nullable=False)
    """1 (piu' alto) .. 10 (aspirante)."""
    military_level: Mapped[int] = mapped_column(default=10, nullable=False)
    is_captain: Mapped[bool] = mapped_column(default=False, nullable=False)
    mercenary: Mapped[bool] = mapped_column(default=False, nullable=False)
    vote: Mapped[str | None] = mapped_column(default=None, nullable=True)
    """Nome del comandante votato come Capoclan (`clvoto`)."""
    diary_read: Mapped[int] = mapped_column(default=0, nullable=False)
    """Id dell'ultima nota del diario segnata come letta."""
    joined_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=lambda: datetime.now(UTC))


class ClanDiary(Base):
    """Una nota del diario di clan (8.4.12); il numero che si legge con `cldiario <n>` e' la posizione, non l'id."""

    __tablename__ = "clan_diary"

    id: Mapped[int] = mapped_column(primary_key=True)
    clan_id: Mapped[int] = mapped_column(ForeignKey("clan.id", ondelete="CASCADE"), index=True, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=lambda: datetime.now(UTC))
