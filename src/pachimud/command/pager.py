"""Pager: gli output lunghi a pagine con `[INVIO o C per continuare/Qualsiasi altro testo per uscire]`."""

from pachimud.character.creature import Creature

PAGE_LINES = 22
"""Righe per pagina (circa 22)."""


async def paginate(character: Creature, lines: list[str]) -> None:
    """Mostra `lines` a pagine di `PAGE_LINES`. Tra una pagina e l'altra chiede una riga al giocatore: vuota o `c` continua,
    qualunque altro testo (o la disconnessione) esce. Lo stato e' nella coroutine del comando, quindi e' per giocatore.
    Senza giocatore, o se il giocatore non puo' rispondere, scrive tutto in una volta."""
    ask = getattr(getattr(character, "player", None), "ask", None)
    if ask is None:
        character.tell(*lines)
        return
    for start in range(0, len(lines), PAGE_LINES):
        character.tell(*lines[start : start + PAGE_LINES])
        if start + PAGE_LINES >= len(lines):
            return
        reply = await ask("", character.t("common.pager"))
        if reply is None or reply.strip().lower() not in ("", "c"):
            return
