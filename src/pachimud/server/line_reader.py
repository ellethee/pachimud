"""Lettura di una riga dal client con un tetto di lunghezza."""

from typing import Any

from telnetlib3.server_shell import LF, NUL, _LineEditor, filter_ansi  # type: ignore[attr-defined]


async def readline_limited(reader: Any, writer: Any, limit: int) -> str | None:
    """Come `readline2` di telnetlib3, ma se la riga supera `limit` caratteri senza andare a capo ritorna `None`
    (il chiamante chiude la connessione): `readline2` accumula senza tetto e, per `max_visible_width`, ricalcola la
    larghezza a ogni carattere (800 KB senza newline = 18 s di CPU)."""
    editor = _LineEditor()
    while True:
        char = await filter_ansi(reader, writer)
        if not char:
            return None
        if char in (LF, NUL) and not editor.command:
            continue
        echo, cmd = editor.feed(char)
        if echo:
            writer.echo(echo.encode("latin-1") if writer.is_binary_writer else echo)
        if cmd is not None:
            return cmd
        if len(editor.command) > limit:
            writer.close()  # riga oltre il tetto: il client e' scorretto o ostile, si chiude subito
            return None
