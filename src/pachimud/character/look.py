"""Come si vede una creatura o un oggetto: marcatori, posizione, aure e
descrizioni degli effetti attivi."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.enums import Position
from pachimud.config.balance import balance
from pachimud.zone.room.enums import SectorType
from pachimud.skill.polymorph import form_name
from pachimud.quest.state import is_target

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object

AFFECT_SKILL = {"POISON": "poison"}
"""Effetti che nei dati non hanno un `name` nell'effetto della magia che li mette (anche `server/gmcp/effects.py` li classifica cosi')."""


def is_evil(ch: Creature) -> bool:
    """`IS_EVIL`."""
    return ch.alignment <= balance.alignment.evil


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


def _marks(viewer: Creature, c: Creature) -> tuple[str, str, str]:
    """I marcatori di `c` per `viewer`: alone rosso (con `DETECT_EVIL`), link dead e AFK."""
    t = viewer.t
    evil = t("room.mark.evil") if viewer.is_affected("DETECT_EVIL") and is_evil(c) else ""
    dead_link = t("linkdead.tag") if not c.is_mob and getattr(c, "player", None) is None else ""
    afk = t("room.mark.afk") if c.afk else ""
    return evil, dead_link, afk


def _posed_line(viewer: Creature, c: Creature, evil: str, dead_link: str, afk: str) -> str:
    """Nome (e titolo, e marcatori di invisibile e schiavo) con la frase della posizione di `c`."""
    t = viewer.t
    name = form_name(c) if not c.is_mob else getattr(c, "short_description", "") or c.name
    title = getattr(c, "title", "") if not c.is_mob else ""
    mark = (t("room.mark.invisible") if c.is_affected("INVISIBLE") else "") + (t("room.mark.charm") if c.is_affected("CHARM") else "")
    other = c.fighting or c.mounted_on
    shown = name + (f" {title}" if title else "") + mark
    return t(f"room.is_here.{position_key(viewer, c)}", player=shown, target=other.name if other else "", player_gender=c.gender) + afk + evil + dead_link


def _room_line(viewer: Creature, c: Creature, count: int) -> str:
    """La riga con cui `viewer` vede `c` nella stanza: descrizione lunga per un mob in piedi, altrimenti nome (e titolo) e posizione."""
    evil, dead_link, afk = _marks(viewer, c)
    long_text = getattr(c, "long_description", "")
    standing = c.position == Position.STANDING and c.fighting is None and c.mounted_on is None
    if c.is_mob and long_text and standing:  # descrizione lunga di un mob nella sua posizione abituale
        line = ("*" if c.is_affected("INVISIBLE") else "") + dead_link + (evil.strip() + " " if evil else "") + (afk.strip() + " " if afk else "") + long_text
    else:
        line = _posed_line(viewer, c, evil, dead_link, afk)
    if count > 1:
        line += f" [{count}]"
    return viewer.t("room.mark.objective") + line if is_target(viewer, c) else line


def _aura_lines(viewer: Creature, c: Creature) -> list[str]:
    """Le righe di aura di `c` (crescita, santuario, scudo di fuoco, oscurita'); il globo di oscurita' copre le altre."""
    t = viewer.t
    gender = {"player_gender": c.gender}
    darkness = c.is_affected("GLOBE_DARKNESS")
    out: list[str] = []
    manager = getattr(viewer.srv, "skill_manager", None)
    skills = manager.skills.values() if manager is not None else ()
    if any(c.is_affected(s.affects[0]) for s in skills if s.growth):
        out.append(t("room.aura.growth", player=c.name, **gender))
    if c.is_affected("SANCTUARY") and not darkness:
        out.append(t("room.aura.sanctuary", player=c.name, **gender))
    if c.is_affected("FIRESHIELD") and not darkness:
        out.append(t("room.aura.fireshield", player=c.name, **gender))
    if darkness:
        out.append(t("room.aura.darkness", player=c.name, **gender))
    return out


def room_lines(viewer: Creature, c: Creature, count: int = 1) -> list[str]:
    """La riga con cui `viewer` vede `c` nella stanza e le righe di aura che la seguono .

    Un mob in piedi mostra la sua descrizione lunga; altrimenti nome (e titolo) e posizione. I marcatori sono quelli:
    invisibile, schiavo, alone rosso (con `DETECT_EVIL`), link dead."""
    return [_room_line(viewer, c, count), *_aura_lines(viewer, c)]


def affect_lines(viewer: Creature, target: Creature) -> list[str]:
    """Una riga per ogni magia attiva su `target` che ha un testo `look`, una sola per magia."""
    manager = getattr(viewer.srv, "skill_manager", None)
    if manager is None:
        return []
    lines: list[str] = []
    seen: set[str] = set()
    for name in target.affects:
        skill = manager.skills.get(AFFECT_SKILL.get(name, "")) or manager.affect_skill(name)
        if skill is None or skill.skill_id in seen or skill.message("look") is None:
            continue
        seen.add(skill.skill_id)
        lines.append(viewer.t(f"skill:{skill.skill_id}.look", target=target.name, target_gender=target.gender))
    return lines


PLURAL_WEAR = frozenset({"HANDS", "FEET", "LEGS", "ARMS"})
"""Guanti, stivali, gambali e bracciali sono al plurale."""


def object_mark_ids(viewer: Creature, obj: Object) -> list[str]:
    """Gli id dei marcatori che `viewer` vede su `obj`, nell'ordine in cui si mostrano: `invisible`, `evil` (`DETECT_EVIL` su un
    oggetto `ANTI_GOOD`), `magic` (`DETECT_MAGIC` su un oggetto `MAGIC`), `reforged` (Occhio del Fabbro), `glow`, `hum`."""
    flags = {f.upper() for f in obj.extra_flags}
    marks = [
        ("invisible", "INVISIBLE" in flags),
        ("evil", "ANTI_GOOD" in flags and viewer.is_affected("DETECT_EVIL")),
        ("magic", "MAGIC" in flags and viewer.is_affected("DETECT_MAGIC")),
        ("reforged", obj.is_reforged and viewer.is_affected("SMITH_EYE")),  # `extras/invasion/smith.py`
        ("glow", "GLOW" in flags),
        ("hum", "HUM" in flags),
    ]
    return [mark for mark, shown in marks if shown]


def object_marks(viewer: Creature, obj: Object, condition: bool = True) -> str:
    """I marcatori di un oggetto (`object_mark_ids`) e, per un'armatura, le sue condizioni (`condition`: non nella
    lista della stanza, senza il modo lungo). Al plurale per guanti, stivali, gambali e bracciali."""
    plural = "_pl" if PLURAL_WEAR & {f.upper() for f in obj.proto.wear_flags} else ""
    out = "".join(viewer.t(f"room.mark.obj_{mark}" + ("" if mark == "invisible" else plural)) for mark in object_mark_ids(viewer, obj))
    if condition and obj.proto.object_type == "ARMOR":
        now, best = obj.armor_class, obj.proto.armor_class
        state = ("destroyed" if now < best // 4 else "repair" if now < best // 3 else "good" if now < best // 2
                 else "very_good" if now < best else "excellent")
        out += viewer.t(f"room.mark.obj_cond_{state}{plural}")
    return out
