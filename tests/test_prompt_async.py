"""Il prompt segue i messaggi arrivati mentre si aspetta un comando."""

import asyncio
from typing import Any

from pachimud.server.player import Player


class _Writer:
    """Writer finto: tiene cio' che riceve."""

    def __init__(self) -> None:
        self.sent = ""

    def write(self, text: str) -> None:
        """Accoda il testo."""
        self.sent += text

    def is_closing(self) -> bool:
        """Sempre aperto."""
        return False


def test_prompt_after_async_output(monkeypatch: Any) -> None:
    """Un solo prompt dopo i messaggi arrivati insieme; nessuno se il prompt non e' a video (editor, menu, comando in corso)."""
    monkeypatch.setattr(Player, "prompt_text", lambda self: "H:3> ")

    async def play() -> None:
        player = Player.__new__(Player)
        writer = _Writer()
        player.writer = writer  # type: ignore[assignment]
        player.tell("fuori")
        await asyncio.sleep(0)
        assert "H:3> " not in writer.sent
        writer.sent, player.at_prompt = "", True
        player.write("colpo\r\n")
        player.tell("altro")
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert writer.sent == "\r\ncolpo\r\n\r\naltro\r\nH:3> "

    asyncio.run(play())
