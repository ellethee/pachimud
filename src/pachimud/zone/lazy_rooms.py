"""Le stanze di `ZoneManager` con celle create su richiesta: un'estensione (la wild) registra un fornitore che, dato un vnum, crea la stanza."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pachimud.zone.room.room import Room


class LazyRooms(dict[int, Room]):
    """Le stanze caricate e, se un fornitore (`providers`: `fn(vnum) -> Room | None`) ne crea di nuove, anche quelle: `rooms[v]`, `rooms.get(v)` e `v in rooms`
    chiedono ai fornitori un vnum sconosciuto; la stanza creata resta in memoria. Senza fornitori e' un dict normale."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.providers: list[Callable[[int], Room | None]] = []
        self.ext: dict[str, Any] = {}
        """Stato in piu' delle estensioni (la wild: `ext["wild"]` e' il suo `WildCells`)."""

    def _made(self, vnum: object) -> Room | None:
        """La stanza `vnum` creata da un fornitore (e tenuta); `None` se nessuno la fa."""
        if not isinstance(vnum, int):
            return None
        for provider in self.providers:
            if (room := provider(vnum)) is not None:
                dict.__setitem__(self, vnum, room)
                return room
        return None

    def __missing__(self, vnum: int) -> Room:
        if (room := self._made(vnum)) is None:
            raise KeyError(vnum)
        return room

    def get(self, vnum: Any, default: Any = None) -> Any:
        """Come `dict.get`, ma chiede ai fornitori."""
        return dict.get(self, vnum) or self._made(vnum) or default

    def __contains__(self, vnum: object) -> bool:
        return dict.__contains__(self, vnum) or self._made(vnum) is not None
