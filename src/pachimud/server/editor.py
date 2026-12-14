"""Editor di testo a piu' righe, usato da `write`, bacheche e posta.

`TextEditor` e' la parte pura (righe accumulate e comandi dell'editor); `Player.edit_text` la collega alla connessione.
Un'estensione scrive `text = await character.player.edit_text(...)`: `None` vuol dire annullato (`/c`) o connessione persa."""

from __future__ import annotations

from dataclasses import dataclass, field

FINISH = ("@", ".", "~", "/s")
"""Una riga con solo uno di questi segni finisce il testo e lo salva (`@` e' quello)."""


@dataclass
class TextEditor:
    """Accumula righe fino a `max_length` caratteri; `feed` ritorna cosa fare dopo ogni riga."""

    max_length: int
    lines: list[str] = field(default_factory=list)
    truncated: bool = False
    """Il testo ha toccato il limite ed e' stato chiuso li' (oltre il massimo il testo finisce)."""

    @property
    def text(self) -> str:
        """Il testo scritto finora, una riga per riga."""
        return "\n".join(self.lines)

    def feed(self, line: str) -> str:
        """Una riga digitata. Ritorna `done` (finito, salvare), `cancel` (`/c`), `list` (`/l`), `help` (`/h`) o `more`."""
        word = line.strip()
        if word in FINISH:
            return "done"
        if word == "/c":
            return "cancel"
        if word == "/l":
            return "list"
        if word == "/h":
            return "help"
        room = self.max_length - len(self.text) - (1 if self.lines else 0)
        if len(line) > room:  # shortcut: tronca alla lettera; niente ritorno a capo a parola intera
            line = line[: max(room, 0)]
            self.truncated = True
        self.lines.append(line)
        return "done" if self.truncated else "more"
