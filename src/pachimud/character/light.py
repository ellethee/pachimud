"""Luce e buio. Il sole non c'e' ancora: una stanza e' buia solo con il flag `DARK`."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.object.enums import ObjectWearPosition as P
from pachimud.zone.room.enums import SectorType
from pachimud.weather import get_weather
from pachimud.zone.room.room import is_outside
from pachimud.character.saving import is_immortal

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object
    from pachimud.zone.room.room import Room


def hours(item: Object) -> int:
    """Ore di luce rimaste (`value[2]`): lo stato dell'istanza o il prototipo; 0 spenta, negativo eterna."""
    return item.state.get("hours", getattr(item.proto, "hours", 0))


def is_lit(item: Object) -> bool:
    """Una `LIGHT` accesa (`value[2]` diverso da 0)."""
    return item.proto.object_type == "LIGHT" and hours(item) != 0


def dark_outside(room: Room) -> bool:
    """All'aperto (non in una stanza `DEATH`) e con poca luce globale; nelle foreste serve piu' luce."""

    weather = get_weather()
    if weather is None or weather.light_level >= 4 or "DEATH" in {f.upper() for f in getattr(room, "flags", ())}:
        return False
    if not hasattr(room, "sector_type") or not is_outside(room):  # una stanza senza settore (finta nei test) non e' all'aperto
        return False
    return weather.light_level <= (1 if room.sector_type in (SectorType.FOREST, SectorType.DARKCITY) else 0)


def is_dark(room: Room) -> bool:
    """Nessun `BRIGHT`, nessuno che porti una luce accesa e flag `DARK` o buio all'aperto."""
    flags = {f.upper() for f in getattr(room, "flags", ())}
    if "BRIGHT" in flags or ("DARK" not in flags and not dark_outside(room)):
        return False
    return not any((lamp := c.equipped.get(P.LIGHT)) is not None and is_lit(lamp) for c in room.characters_present)


def can_see_obj(ch: Creature, obj: Object) -> bool:
    """Un immortale vede tutto; chi ha la vista vera anche; in una stanza buia si vedono solo gli oggetti
    `GLOW`; un cieco non vede; `DETECT_INVIS` fa vedere gli invisibili."""

    flags = {f.upper() for f in obj.extra_flags}
    if obj.has_extra("META_INVISIBLE"):  # `META-INVISIBILE`: solo gli immortali
        return is_immortal(ch)
    if is_immortal(ch) or ch.is_affected("TRUE_SIGHT"):
        return True
    if is_dark(ch.room) and "GLOW" not in flags:
        return False
    if ch.is_affected("BLIND"):
        return False
    return ch.is_affected("DETECT_INVIS") or "INVISIBLE" not in flags


def sees_in_dark(ch: Creature) -> bool:
    """Gli immortali, e chi ha l'infravisione (`INFRARED`, o `DARK_VISION`) vedono anche al buio."""

    return is_immortal(ch) or ch.is_affected("INFRARED") or ch.is_affected("DARK_VISION")


def put_out_underwater(ch: Creature) -> bool:
    """Entrando sott'acqua una luce accesa che si tiene in mano si spegne subito (una eterna resta).
    Ritorna se si e' spenta."""
    lamp = ch.equipped.get(P.LIGHT)
    if ch.room.sector_type != SectorType.UNDERWATER or lamp is None or lamp.proto.object_type != "LIGHT" or hours(lamp) <= 0:
        return False
    lamp.state["hours"] = 0
    return True


def burn(ch: Creature) -> bool:
    """Un tick: la luce accesa che si porta perde un'ora. Ritorna se si e' appena spenta."""
    lamp = ch.equipped.get(P.LIGHT)
    if lamp is None or lamp.proto.object_type != "LIGHT" or hours(lamp) <= 0:
        return False
    lamp.state["hours"] = hours(lamp) - 1
    return lamp.state["hours"] == 0
