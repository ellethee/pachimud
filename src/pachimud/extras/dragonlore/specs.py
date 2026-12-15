"""La spec_proc `saggio_dei_draghi`."""

from __future__ import annotations

from typing import Any

from pachimud.api import mob_special


@mob_special("saggio_dei_draghi")
def saggio_dei_draghi(mob: Any, event: str, **ctx: Any) -> bool:
    """Marca il mob da cui si studia la consapevolezza del drago (`dragonlore`); non fa altro."""
    return False
