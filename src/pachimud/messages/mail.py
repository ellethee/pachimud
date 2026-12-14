"""Posta fra giocatori: le lettere aspettano nel DB finche' il destinatario le ritira."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, func, select

from pachimud.character.models import PlayerCharacter
from pachimud.messages.models import MailMessage


async def real_name(srv: Any, name: str) -> str | None:
    """Il nome come e' scritto nel DB di un personaggio che esiste (senza distinguere le maiuscole), o `None`."""
    async with srv.get_session() as session:
        return (
            await session.execute(select(PlayerCharacter.name).where(func.lower(PlayerCharacter.name) == name.lower()))
        ).scalar_one_or_none()


async def send(srv: Any, recipient: str, sender: str, text: str) -> None:
    """Mette una lettera in attesa per `recipient`."""
    async with srv.get_session() as session:
        session.add(MailMessage(recipient=recipient.lower(), sender=sender, text=text))
        await session.commit()


async def has_mail(srv: Any, name: str) -> bool:
    """Ci sono lettere in attesa per `name`?"""
    async with srv.get_session() as session:
        found = await session.execute(select(MailMessage.id).where(MailMessage.recipient == name.lower()).limit(1))
        return found.first() is not None


async def pending(srv: Any, name: str) -> list[MailMessage]:
    """Le lettere in attesa per `name`, dalla piu' vecchia."""
    async with srv.get_session() as session:
        return list(
            (await session.execute(select(MailMessage).where(MailMessage.recipient == name.lower()).order_by(MailMessage.id)))
            .scalars()
        )


async def discard(srv: Any, rows: list[MailMessage]) -> None:
    """Cancella le lettere consegnate: da chiamare dopo aver salvato chi le ha ricevute."""
    async with srv.get_session() as session:
        await session.execute(delete(MailMessage).where(MailMessage.id.in_([r.id for r in rows])))
        await session.commit()