"""Silenzio: chi e' silenziato, o e' in una stanza `SILENCE` o sott'acqua, non parla."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.zone.room.enums import SectorType

if TYPE_CHECKING:
    from pachimud.character.creature import Creature


def check_soundproof(ch: Creature) -> bool:
    """`check_soundproof`: `ch` non puo' emettere ne' sentire suoni (effetto `SILENCE`, stanza `SILENCE`, sott'acqua)."""
    room = getattr(ch, "room", None)
    if ch.is_affected("SILENCE"):
        return True
    if room is None:
        return False
    return "SILENCE" in {f.upper() for f in getattr(room, "flags", ())} or getattr(room, "sector_type", None) == SectorType.UNDERWATER


def apply_soundproof(ch: Creature) -> bool:
    """`apply_soundproof`: se `ch` non puo' fare rumore lo avvisa e ritorna `True` (il comando si ferma)."""
    if ch.is_affected("SILENCE"):
        ch.message(ch.t("soundproof.silenced"))
        return True
    room = ch.room
    if "SILENCE" in {f.upper() for f in getattr(room, "flags", ())}:
        ch.message(ch.t("soundproof.room"))
        return True
    if getattr(room, "sector_type", None) == SectorType.UNDERWATER:
        ch.message(ch.t("soundproof.underwater"))
        return True
    return False
