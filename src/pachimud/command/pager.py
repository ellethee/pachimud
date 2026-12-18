"""Pager: gli output lunghi a pagine con `[INVIO o C per continuare/Qualsiasi altro testo per uscire]`."""

from pachimud.character.creature import Creature
from pachimud.config.balance import balance


async def paginate(character: Creature, lines: list[str]) -> None:
    """Mostra `lines` a pagine di `limits.page_lines`. Tra una pagina e l'altra chiede una riga al giocatore: vuota o `c` continua,
    qualunque altro testo (o la disconnessione) esce. Lo stato e' nella coroutine del comando, quindi e' per giocatore.
    Senza giocatore, o se il giocatore non puo' rispondere, scrive tutto in una volta."""
    ask = getattr(getattr(character, "player", None), "ask", None)
    if ask is None:
        character.tell(*lines)
        return
    page = balance.limits.page_lines
    for start in range(0, len(lines), page):
        character.tell(*lines[start : start + page])
        if start + page >= len(lines):
            return
        reply = await ask("", character.t("common.pager"))
        if reply is None or reply.strip().lower() not in ("", "c"):
            return
