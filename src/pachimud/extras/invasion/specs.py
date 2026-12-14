"""La spec_proc del mastro fabbro (manuale 9.9.4): `fabbro`."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.api import mob_special

if TYPE_CHECKING:
    from pachimud.character.creature import Creature


@mob_special("fabbro")
def fabbro(mob: Creature, event: str, **ctx: Any) -> bool:
    """Il mastro fabbro: marca il mob dove si spendono gli scalpi (`invasions lista|compro`, `extras/invasion/service.py`); non fa altro."""
    return False
