"""Editor di testo a piu' righe: parte pura e collegamento al `Player`."""

import asyncio
from typing import Any

from pachimud.server.editor import TextEditor
from pachimud.server.player import Player


def test_editor_accumula_e_finisce_con_la_chiocciola() -> None:
    ed = TextEditor(100)
    assert [ed.feed("ciao"), ed.feed("mondo"), ed.feed("@")] == ["more", "more", "done"]
    assert ed.text == "ciao\nmondo" and not ed.truncated


def test_editor_comandi_e_limite() -> None:
    ed = TextEditor(10)
    assert ed.feed("/l") == "list" and ed.feed("/c") == "cancel" and ed.feed("/h") == "help"
    assert ed.feed("1234567890123") == "done" and ed.truncated and ed.text == "1234567890"
    assert TextEditor(5).feed(".") == "done"


class _Fake:
    """Un `Player` senza rete: `ask` legge da una lista (None = disconnesso) e `tell` registra."""

    def __init__(self, inputs: list[str | None]) -> None:
        self.inputs, self.out = inputs, []

    async def ask(self, *_: str, strip: bool = True) -> str | None:
        return self.inputs.pop(0)

    def tell(self, *lines: str) -> None:
        self.out.extend(lines)

    def t(self, key: str, **_: Any) -> str:
        return key


def _edit(inputs: list[str | None], **kw: Any) -> tuple[str | None, _Fake]:
    fake = _Fake(inputs)
    return asyncio.run(Player.edit_text(fake, "intro", **kw)), fake  # type: ignore[arg-type]


def test_edit_text_salva_annulla_e_disconnessione() -> None:
    assert _edit(["uno", "due", "@"])[0] == "uno\ndue"
    assert _edit(["uno", "/c"])[0] is None
    assert _edit(["uno", None])[0] is None  # connessione persa a meta': niente testo
    assert _edit(["@"])[0] is None  # testo vuoto
    text, fake = _edit(["abcdefghij", "k"], max_length=5)
    assert text == "abcde" and "editor.too_long" in fake.out
    text, fake = _edit(["uno", "/l", "@"])
    assert text == "uno" and any(line.endswith("] uno") for line in fake.out)
