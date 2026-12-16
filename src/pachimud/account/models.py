import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Self

import sqlalchemy as sa
from sqlalchemy import String, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column, relationship, selectinload

from pachimud.account.security import hash_password
from pachimud.database.base import Base
from pachimud.database.sa_helpers import UTCDateTime
from pachimud.account.security import verify_password
from sqlalchemy import update
from pachimud.server.instance import get_server


class UserAlreadyExistsError(Exception):
    """Username o email già presenti nel database."""


if TYPE_CHECKING:
    from pachimud.character.models import PlayerCharacter


class Account(Base):
    """Class representing an account in the game."""

    __tablename__ = "account"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(default=None, unique=True, index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=lambda: datetime.now(UTC))
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None, nullable=True)
    is_banned: Mapped[bool] = mapped_column(default=False, nullable=False)
    language: Mapped[str | None] = mapped_column(default=None, nullable=True)
    """Codice lingua dei messaggi (un catalogo di `definitions/locales/`); `None`: quella predefinita del server."""

    objectives: Mapped[dict] = mapped_column(sa.JSON, default=dict, nullable=False)
    """Obiettivi di profilo (`objectives/service.py`): `{"counters": {...}, "seen": {...}, "done": {obiettivo: data}}`."""

    characters: Mapped[list["PlayerCharacter"]] = relationship(back_populates="account")

    @classmethod
    async def create(cls, username: str, password: str, email: str | None = None) -> "Account":
        """Crea e salva l'account; `UserAlreadyExistsError` se nome o email sono gia' presi."""

        server = get_server()
        account = cls(
            username=username,
            email=email,
            password_hash=await asyncio.to_thread(hash_password, password),
        )

        async with server.get_session() as session:
            session.add(account)
            try:
                await session.commit()
            except IntegrityError as exc:
                await session.rollback()
                raise UserAlreadyExistsError(
                    f"Username o email già registrati: {username} / {email}"
                ) from exc
            await session.refresh(account, attribute_names=["characters"])
        return account

    @classmethod
    async def get_by_username(cls, username: str) -> Self | None:
        """L'account `username` senza distinguere le maiuscole (come i nomi dei personaggi); se ce ne sono piu' varianti (create
        prima che il confronto le ignorasse) vince quella scritta uguale, poi la piu' vecchia."""

        server = get_server()
        async with server.get_session() as session:
            result = await session.execute(
                select(cls).where(sa.func.lower(cls.username) == username.lower())
                .order_by((cls.username == username).desc(), cls.id).limit(1).options(selectinload(cls.characters))
            )
            return result.scalars().first()

    async def check_password(self, password: str) -> bool:
        """Ritorna `True` se `password` corrisponde all'hash dell'account, verificato in un thread a parte."""

        # argon2 costa decine di millisecondi di CPU (64 MB): fuori dal loop, altrimenti ogni login blocca tutti i giocatori
        return await asyncio.to_thread(verify_password, self.password_hash, password)

    async def set_password(self, password: str) -> None:
        """Cambia la password dell'account e la salva sul DB."""

        self.password_hash = await asyncio.to_thread(hash_password, password)
        async with get_server().get_session() as session:
            await session.execute(update(Account).where(Account.id == self.id).values(password_hash=self.password_hash))
            await session.commit()

    async def touch_login(self) -> None:
        """Registra l'ora dell'ultimo accesso."""

        self.last_login_at = datetime.now(UTC)
        async with get_server().get_session() as session:
            await session.execute(update(Account).where(Account.id == self.id).values(last_login_at=self.last_login_at))
            await session.commit()
