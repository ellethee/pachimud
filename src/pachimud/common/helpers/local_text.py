"""Un testo di gioco che esiste in piu' lingue e si risolve per chi lo legge."""

from __future__ import annotations

from typing import Any


class LocalText(str):
    """Una `str` con le sue traduzioni in `texts` (lingua -> testo). Vale come il testo nella lingua predefinita ovunque serva una
    stringa; `Translator.fill` la traduce da se' quando e' un parametro di un messaggio, chi la stampa da solo usa `localized`."""

    texts: dict[str, str]
    default_language = "it"
    """La lingua di chi non ne indica una: la imposta il server da `default_language`."""

    def __new__(cls, texts: dict[str, str]) -> LocalText:
        """Il testo con le sue traduzioni (almeno una)."""
        self = str.__new__(cls, texts.get(cls.default_language) or next(iter(texts.values())))
        self.texts = texts
        return self


def localized(text: Any, lang: str | None) -> Any:
    """`text` nella lingua `lang` se e' un `LocalText` che la conosce, altrimenti `text` com'e'."""
    return text.texts.get(lang or LocalText.default_language, str(text)) if isinstance(text, LocalText) else text


def text_for(viewer: Any, text: Any) -> Any:
    """`text` nella lingua di `viewer` (una creatura; senza giocatore vale la lingua predefinita)."""
    return localized(text, getattr(getattr(viewer, "player", None), "language", None))
