"""Messaggi a una folla (F12.12C): il testo si compone una volta per lingua e per «come lo vede» il destinatario, non una volta per
destinatario. In una stanza con 50 giocatori un colpo costava 50 traduzioni e 50 `str.format` quasi identiche."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pachimud.character.creature import Creature


class Composed:
    """I testi di un messaggio gia' composti, da riusare per i destinatari che ne leggerebbero lo stesso.

    Un'istanza vale per un solo invio (una chiamata di `Room.echo`, un colpo): `text` ritorna cio' che `build()` compone per il
    primo destinatario di ogni coppia (lingua, firma) e lo riusa per i seguenti. La firma elenca cio' che nel testo cambia da un
    destinatario all'altro a parita' di lingua (come vede chi agisce, che ruolo ha nel colpo...). Un testo che usa i dati di
    chi legge (`Translator.viewer_specific`) o che non si puo' analizzare si compone sempre per ognuno, come prima."""

    __slots__ = ("_texts",)

    def __init__(self) -> None:
        self._texts: dict[tuple[str | None, str, Hashable], str] = {}

    def text(self, viewer: Creature, key: str, signature: Hashable, build: Callable[[], str]) -> str:
        """Il testo di `key` per `viewer`: `build()` lo compone (con `viewer.t`), una volta per (lingua, `signature`)."""
        player = getattr(viewer, "player", None)  # `getattr`: nei test le «creature» sono a volte oggetti finti
        i18n = getattr(getattr(player, "server", None) or getattr(viewer, "srv", None), "i18n", None)
        lang = getattr(player, "language", None)
        if i18n is None or not hasattr(i18n, "viewer_specific") or i18n.viewer_specific(key, lang):
            return build()
        slot = (lang, key, signature)
        text = self._texts.get(slot)
        if text is None:
            self._texts[slot] = text = build()
        return text
