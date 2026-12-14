"""Come si vede una creatura o un oggetto: marcatori, posizione, aure e
descrizioni degli effetti attivi."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.enums import Position
from pachimud.zone.room.enums import SectorType
from pachimud.skill.polymorph import form_name

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object

EVIL = -350
"""Allineamento fino a -350."""

_AFFECT_SKILL = {"POISON": "poison"}
"""Effetti che nei dati non hanno un `name` nell'effetto della magia che li mette."""


def is_evil(ch: Creature) -> bool:
    """`IS_EVIL`."""
    return ch.alignment <= EVIL


def _in_deep_water(ch: Creature) -> bool:
    return getattr(ch.room, "sector_type", None) == SectorType.WATER_NOSWIM


def position_key(viewer: Creature, c: Creature) -> str:
    """La chiave `room.is_here.<x>` per la posizione di `c`, con le varianti (volo, acqua profonda, combattimento)."""
    pos = c.position
    water = _in_deep_water(c)
    if c.mounted_on is not None:
        return "mounted"
    if pos == Position.FIGHTING:
        if c.fighting is None:
            return "fighting_air"
        if c.fighting is viewer:
            return "fighting_you"
        return "fighting" if c.fighting.room is c.room else "fighting_gone"
    if pos == Position.STANDING:
        return "flying" if c.is_affected("FLYING") else "floating" if water else "standing"
    if water and pos in (Position.SITTING, Position.RESTING, Position.SLEEPING):
        return "floating" if pos == Position.SITTING else f"{pos.name.lower()}_water"
    return pos.name.lower()


def room_lines(viewer: Creature, c: Creature, count: int = 1) -> list[str]:
    """La riga con cui `viewer` vede `c` nella stanza e le righe di aura che la seguono .

    Un mob in piedi mostra la sua descrizione lunga; altrimenti nome (e titolo) e posizione. I marcatori sono quelli:
    invisibile, schiavo, alone rosso (con `DETECT_EVIL`), link dead."""
    t = viewer.t
    gender = {"player_gender": c.gender}
    evil = t("room.mark.evil") if viewer.is_affected("DETECT_EVIL") and is_evil(c) else ""
    dead_link = t("linkdead.tag") if not c.is_mob and getattr(c, "player", None) is None else ""
    invisible = c.is_affected("INVISIBLE")
    afk = t("room.mark.afk") if c.afk else ""
    long_text = getattr(c, "long_description", "")
    standing = c.position == Position.STANDING and c.fighting is None and c.mounted_on is None
    if c.is_mob and long_text and standing:  # descrizione lunga di un mob nella sua posizione abituale
        line = ("*" if invisible else "") + dead_link + (evil.strip() + " " if evil else "") + (afk.strip() + " " if afk else "") + long_text
    else:

        name = form_name(c) if not c.is_mob else getattr(c, "short_description", "") or c.name
        title = getattr(c, "title", "") if not c.is_mob else ""
        mark = (t("room.mark.invisible") if invisible else "") + (t("room.mark.charm") if c.is_affected("CHARM") else "")
        other = c.fighting or c.mounted_on
        target = other.name if other else ""
        shown = name + (f" {title}" if title else "") + mark
        line = t(f"room.is_here.{position_key(viewer, c)}", player=shown, target=target, **gender) + afk + evil + dead_link
    if count > 1:
        line += f" [{count}]"
    from pachimud.quest.state import is_target  # in funzione: rompe un ciclo di import

    if is_target(viewer, c):
        line = t("room.mark.objective") + line
    out = [line]
    darkness = c.is_affected("GLOBE_DARKNESS")
    if any(c.is_affected(n) for n in ("ANIMAL_GROWTH", "INSECT_GROWTH", "VEGGIE_GROWTH")):
        out.append(t("room.aura.growth", player=c.name, **gender))
    if c.is_affected("SANCTUARY") and not darkness:
        out.append(t("room.aura.sanctuary", player=c.name, **gender))
    if c.is_affected("FIRESHIELD") and not darkness:
        out.append(t("room.aura.fireshield", player=c.name, **gender))
    if darkness:
        out.append(t("room.aura.darkness", player=c.name, **gender))
    return out


def affect_lines(viewer: Creature, target: Creature) -> list[str]:
    """Una riga per ogni magia attiva su `target` che ha un testo `look`, una sola per magia."""
    manager = getattr(viewer.srv, "skill_manager", None)
    if manager is None:
        return []
    lines: list[str] = []
    seen: set[str] = set()
    for name in target.affects:
        skill = manager.skills.get(_AFFECT_SKILL.get(name, "")) or manager.affect_skill(name)
        if skill is None or skill.skill_id in seen or skill.message("look") is None:
            continue
        seen.add(skill.skill_id)
        lines.append(viewer.t(f"skill:{skill.skill_id}.look", target=target.name, target_gender=target.gender))
    return lines


PLURAL_WEAR = frozenset({"HANDS", "FEET", "LEGS", "ARMS"})
"""Guanti, stivali, gambali e bracciali sono al plurale."""


def object_marks(viewer: Creature, obj: Object, condition: bool = True) -> str:
    """I marcatori di un oggetto: invisibile, alone rosso (`DETECT_EVIL` su un oggetto `ANTI_GOOD`), alone blu
    (`DETECT_MAGIC` su un oggetto `MAGIC`), luminoso, ronzio e, per un'armatura, le sue condizioni (`condition`: non nella
    lista della stanza, senza il modo lungo). Al plurale per guanti, stivali, gambali e bracciali."""
    flags = {f.upper() for f in obj.extra_flags}
    plural = "_pl" if PLURAL_WEAR & {f.upper() for f in obj.proto.wear_flags} else ""
    out = viewer.t("room.mark.obj_invisible") if "INVISIBLE" in flags else ""
    if "ANTI_GOOD" in flags and viewer.is_affected("DETECT_EVIL"):
        out += viewer.t(f"room.mark.obj_evil{plural}")
    if "MAGIC" in flags and viewer.is_affected("DETECT_MAGIC"):
        out += viewer.t(f"room.mark.obj_magic{plural}")
    if obj.is_reforged and viewer.is_affected("SMITH_EYE"):  # Occhio del Fabbro (`extras/invasion/smith.py`)
        out += viewer.t(f"room.mark.obj_reforged{plural}")
    if "GLOW" in flags:
        out += viewer.t(f"room.mark.obj_glow{plural}")
    if "HUM" in flags:
        out += viewer.t(f"room.mark.obj_hum{plural}")
    if condition and obj.proto.object_type == "ARMOR":
        now, best = obj.armor_class, obj.proto.armor_class  # type: ignore[union-attr]
        state = ("destroyed" if now < best // 4 else "repair" if now < best // 3 else "good" if now < best // 2
                 else "very_good" if now < best else "excellent")
        out += viewer.t(f"room.mark.obj_cond_{state}{plural}")
    return out
