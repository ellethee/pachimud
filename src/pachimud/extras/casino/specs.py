"""La spec di stanza `casa_da_gioco`: marca la stanza dove si gioca alla slot machine (`play`); non fa altro."""

from __future__ import annotations

from typing import Any

from pachimud.api import room_special


@room_special("casa_da_gioco")
def casa_da_gioco(room: Any, event: str, **ctx: Any) -> bool:
    """Marcatore: la logica e' in `commands.py`."""
    return False
