"""Sostituti per i test: un `NS(...)` che il controllo dei tipi accetta al posto di qualunque oggetto del motore."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any


class NS(SimpleNamespace, Any):
    """`SimpleNamespace` che pyright tratta come `Any`: passa al posto di un `Character`, `Room`, `Player`...

    I test usano il duck typing apposta (basta qualche attributo); senza questo ogni chiamata
    avrebbe bisogno di un `# type: ignore[arg-type]`.
    """
