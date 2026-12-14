"""Bacheche: messaggi nel DB con una copia in memoria, caricata una volta sola."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from logging import getLogger
from typing import Any

from sqlalchemy import delete, select

from pachimud.messages.models import BoardMessage

log = getLogger(__name__)


@dataclass
class Msg:
    """Un messaggio di bacheca; il numero con cui si legge e' la posizione (da 1) nella sua bacheca."""

    id: int
    author: str
    title: str
    text: str
    date: datetime


@dataclass
class BoardStore:
    """Tutte le bacheche: `boards[board_id]` e' l'elenco dei messaggi dal piu' vecchio."""

    boards: dict[str, list[Msg]] = field(default_factory=dict)
    loaded: bool = False

    async def ensure_loaded(self, srv: Any) -> None:
        """Legge i messaggi dal DB la prima volta; un errore del DB e' loggato e si riprova al prossimo accesso."""
        if self.loaded:
            return
        try:
            async with srv.get_session() as session:
                rows = (await session.execute(select(BoardMessage).order_by(BoardMessage.id))).scalars().all()
        except Exception:
            log.exception("Bacheche: impossibile leggere i messaggi")
            return
        fresh: dict[str, list[Msg]] = {}
        for row in rows:
            fresh.setdefault(row.board_id, []).append(Msg(row.id, row.author, row.title, row.text, row.created_at))
        self.boards, self.loaded = fresh, True  # da' il DB: un messaggio scritto mentre la lettura falliva e' gia' tra le righe

    def messages(self, board_id: str) -> list[Msg]:
        """I messaggi della bacheca (lista vuota se non ne ha)."""
        return self.boards.setdefault(board_id, [])

    async def add(self, srv: Any, board_id: str, author: str, title: str, text: str) -> Msg:
        """Salva un nuovo messaggio nel DB e lo aggiunge in fondo alla bacheca."""
        row = BoardMessage(board_id=board_id, author=author, title=title, text=text)
        async with srv.get_session() as session:
            session.add(row)
            await session.commit()
            await session.refresh(row)
        msg = Msg(row.id, author, title, text, row.created_at)
        self.messages(board_id).append(msg)
        return msg

    def pop(self, board_id: str, number: int) -> Msg | None:
        """Toglie dalla copia in memoria il messaggio `number` (da 1); `None` se non esiste. Il DB lo cancella `delete_row`."""
        msgs = self.messages(board_id)
        return msgs.pop(number - 1) if 1 <= number <= len(msgs) else None

    async def delete_row(self, srv: Any, msg: Msg) -> None:
        """Cancella dal DB un messaggio tolto con `pop`."""
        async with srv.get_session() as session:
            await session.execute(delete(BoardMessage).where(BoardMessage.id == msg.id))
            await session.commit()

    async def remove(self, srv: Any, board_id: str, number: int) -> bool:
        """`pop` e cancellazione dal DB insieme; falso se il messaggio non esiste."""
        if (msg := self.pop(board_id, number)) is None:
            return False
        await self.delete_row(srv, msg)
        return True

    def counts(self) -> list[dict[str, Any]]:
        """`[{board_id, count}]` dalla copia in memoria, nell'ordine dei `board_id`."""
        return [{"board_id": b, "count": len(m)} for b, m in sorted(self.boards.items())]

    async def delete_id(self, srv: Any, board_id: str, row_id: int) -> int | None:
        """Cancella dal DB e dalla copia in memoria il messaggio con quell'id riga; i messaggi rimasti, o `None` se non c'e'."""
        await self.ensure_loaded(srv)
        msgs = self.messages(board_id)
        if (msg := next((m for m in msgs if m.id == row_id), None)) is None:
            return None
        await self.delete_row(srv, msg)
        msgs.remove(msg)
        return len(msgs)

    async def clear(self, srv: Any, board_id: str) -> int:
        """Svuota una bacheca nel DB e in memoria (anche i messaggi non ancora caricati); quanti ne ha tolti."""
        await self.ensure_loaded(srv)
        async with srv.get_session() as session:
            await session.execute(delete(BoardMessage).where(BoardMessage.board_id == board_id))
            await session.commit()
        msgs = self.messages(board_id)
        removed = len(msgs)
        msgs.clear()
        return removed


def store(srv: Any) -> BoardStore:
    """Le bacheche del server (create alla prima richiesta)."""
    if (found := getattr(srv, "board_store", None)) is None:
        found = srv.board_store = BoardStore()
    return found
