"""La spec_proc delle stanze di culto: `altare`."""

from __future__ import annotations

from typing import Any

from pachimud.api import room_special


@room_special("altare")
def altare(room: Any, event: str, **ctx: Any) -> bool:
    """L'altare: marca la stanza dove si sceglie la divinita' (`devote`), si fanno le offerte (`tribute`) e si invocano i doni (`invoke`); non fa altro."""
    return False
