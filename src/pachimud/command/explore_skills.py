"""Abilita' di esplorazione e sopravvivenza: `scan` (`spot`), `first aid`, `find food` e `find water`."""

from random import randint
from typing import TYPE_CHECKING

from pachimud.character.creature import Creature, has_skills
from pachimud.character.enums import Position
from pachimud.character.classes.abilities import ability_level
from pachimud.character.saving import is_immortal
from pachimud.common.helpers.dice import roll
from pachimud.fight.combat import learn_cap, learn_from_mistake, set_wait, violence_pulses
from pachimud.zone.room.enums import Direction, DoorFlag
from pachimud.zone.room.room import Room, can_see, is_outside

from .fight_skills import _learned, skill_param
from .registry import command

if TYPE_CHECKING:
    from pachimud.object.object import Object

GROUP = "skills"
GROUP_DESCRIPTION = "Abilita'"
_DIRECTIONS = ("north", "east", "south", "west", "up", "down")


def clear_path(room: Room, direction: Direction) -> Room | None:
    """La stanza oltre l'uscita se si vede attraverso: l'uscita esiste, porta in un'altra stanza della stessa
    zona, non e' chiusa e la stanza di la' ha l'uscita opposta che torna qui (niente uscite a senso unico)."""
    exit_ = room.exits.get(direction)
    target = exit_.target_room if exit_ else None
    if exit_ is None or target is None or target.is_void or exit_.door_flag != DoorFlag.NONE and not exit_.is_open:
        return None
    if getattr(room, "zone_id", 0) != getattr(target, "zone_id", 0):
        return None
    back = target.exits.get(direction.opposite)
    return target if back is not None and back.target_vnum == room.vnum else None


def _direction(ch: Creature, word: str) -> int | None:
    """La direzione indicata (anche abbreviata, in inglese o nella lingua di `ch`), o `None`."""
    word = word.lower()
    for i, name in enumerate(_DIRECTIONS):
        if name.startswith(word) or ch.t(f"directions.{name}").lower().startswith(word):
            return i
    return None


@command("scan")
def scan_cmd(character: Creature, *words: str) -> None:
    """Guarda attorno a te, o in una direzione, per vedere chi c'e' nelle stanze vicine (`spot`): un mortale vede fino a due
    stanze di distanza e solo se riesce l'abilita', gli immortali fino a sei."""
    ch = character
    immortal = is_immortal(ch)
    max_range = 6
    if not immortal:
        if not _learned(ch, "spot"):
            ch.message(ch.t("skill:spot.errors.untrained"))
            return
        if randint(1, 101) > _learned(ch, "spot"):
            ch.message(ch.t("skill:spot.errors.nobody"))
            set_wait(ch, 2 * violence_pulses(ch))
            return
        max_range = 2
    sd = _direction(ch, words[0]) if words else None
    dirs = range(6) if sd is None else (sd,)
    if sd is None:
        ch.qrm(to_me="skill:spot.player.around", to_room="skill:spot.room.around")
    else:
        ch.qrm(to_me="skill:spot.player.toward", to_room="skill:spot.room.toward", params={"dir": ch.t(f"skill:spot.toward.{sd}")})
    lines: list[str] = []
    for other in ch.room.characters_present:  # prima la stanza in cui si e'
        if other is not ch and can_see(ch, other) and not other.hidden:
            lines.append(f"{other.name:>30} : {ch.t('skill:spot.range.0')}")
    for d in dirs:
        room, direction = ch.room, Direction(d)
        for distance in range(1, max_range + 1):
            if (room := clear_path(room, direction)) is None:
                break
            for other in room.characters_present:
                if can_see(ch, other) and not other.hidden:
                    lines.append(f"{other.name:>30} : {ch.t(f'skill:spot.range.{distance}')} {ch.t(f'skill:spot.dir.{d}')}")
    if lines:
        ch.tell(*lines)
    else:
        ch.message(ch.t("skill:spot.errors.nobody"))
    set_wait(ch, (3 if sd is None else 1) * violence_pulses(ch))


@command("first")
def first_aid_cmd(character: Creature, *_: str) -> None:
    """`first aid`: medica le tue ferite (1d4 punti piu' il livello in una classe da guerriero); poi devi aspettare."""
    ch = character
    if ch.is_mob:
        return
    if ch.is_affected("FIRST_AID"):
        ch.message(ch.t("skill:first_aid.errors.wait"))
        return
    ch.message(ch.t("skill:first_aid.player.try"))
    level = ability_level(ch, "first_aid")
    learned = _learned(ch, "first_aid")
    if randint(1, 101) < learned:
        ch.hit_points_current = min(ch.hit_points_max, ch.hit_points_current + roll(1, 4) + level)
        ch.affects["FIRST_AID"] = skill_param(ch, "first_aid", "duration")
    else:
        ch.affects["FIRST_AID"] = skill_param(ch, "first_aid", "fail_duration")
        learn_from_mistake(ch, "first_aid", silent=True)


def new_created(ch: Creature, skill_id: str) -> "Object | None":
    """Un'istanza dell'oggetto di `creates:` dell'abilita' `skill_id`; `None` se l'abilita' non lo dichiara o il mondo non lo ha."""
    skill = ch.srv.skill_manager.skills.get(skill_id)
    if skill is None or skill.creates is None:
        return None
    try:
        return ch.srv.object_manager.get_new_instance(skill.creates)
    except (ValueError, AttributeError):
        return None


def _find(ch: Creature, skill_id: str) -> None:
    """`find food` / `find water`: all'aperto e almeno in piedi, riesce con la percentuale dell'abilita' e da' un oggetto."""
    if ch.is_mob:
        return
    if not _learned(ch, skill_id):
        ch.message(ch.t(f"skill:{skill_id}.errors.untrained"))
    elif not is_outside(ch.room):
        ch.message(ch.t(f"skill:{skill_id}.errors.outside"))
    elif ch.position <= Position.SITTING or randint(1, 101) > _learned(ch, skill_id):
        ch.qrm(to_me=f"skill:{skill_id}.player.fail", to_room=f"skill:{skill_id}.room.fail")
    else:
        ch.qrm(to_me=f"skill:{skill_id}.player.found", to_room=f"skill:{skill_id}.room.found")
        if (item := new_created(ch, skill_id)) is not None:
            ch.inventory.append(item)
    if ch.position > Position.SITTING and _learned(ch, skill_id) and is_outside(ch.room):
        set_wait(ch, 3 * violence_pulses(ch))


@command("find")
def find_cmd(character: Creature, *words: str) -> None:
    """`find food` o `find water`: cerca qualcosa da mangiare o da bere all'aperto (rangers)."""
    what = words[0] if words else ""
    if what == "food":
        _find(character, "find_food")
    elif what == "water":
        _find(character, "find_water")
    else:
        character.message(character.t("commands.skills.find.errors.usage"))


@command("spy")
def spy_cmd(character: Creature, *_: str) -> None:
    """`spy`: per un po' guardi oltre le uscite (`SCRYING`); se sbagli la durata c'e' ma non vedi (e impari un poco)."""
    ch = character
    if ch.is_mob:
        return
    ch.message(ch.t("skill:spy.player.try"))
    if ch.is_affected("SCRYING"):
        return
    if "SPY" in ch.affects:
        ch.message(ch.t("skill:spy.errors.already"))
        return
    learned = _learned(ch, "spy")
    ticks = learned // 10 + 1
    ch.affects["SPY"] = ticks
    if randint(1, 101) > learned:
        if has_skills(ch) and 0 < learned < learn_cap(ch) and randint(1, 101) > learned:
            ch.skill_percentages["spy"] = learned + 1
    else:
        ch.affects["SCRYING"] = ticks
