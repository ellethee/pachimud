"""`track`: segue le tracce di una creatura e dice verso dove vanno."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.creature import Creature
from pachimud.character.light import is_dark
from pachimud.character.race.kinds import is_kind
from pachimud.character.classes.abilities import classes_of
from pachimud.character.saving import is_immortal, max_level
from pachimud.fight.combat import everyone, set_wait, violence_pulses
from pachimud.zone.pathfinding import find_path

from .registry import command

if TYPE_CHECKING:
    from pachimud.zone.room.room import Room
    from pachimud.zone.room.enums import Direction

GROUP = "explore"
GROUP_DESCRIPTION = "Esplorazione"

MIN_GLOB_TRACK_LEV = 31
"""Sotto questo livello si segue una traccia solo nella propria zona (`MIN_GLOB_TRACK_LEV`)."""
MAX_ROOMS = 5000


def _named(prey: Creature, name: str) -> bool:
    """`isname`: una parola chiave del bersaglio inizia per `name`."""
    words = (getattr(prey, "keywords", "") or prey.name).lower().split()
    return any(w.startswith(name.lower()) for w in words)


def hunt_distance(ch: Creature) -> int:
    """La distanza massima della ricerca: la percentuale di `hunt` per l'`hunt_multiplier` di ogni classe (ranger x3, ladro x2) e della razza (elfo x2);
    demoni, diavoli e immortali sempre al massimo."""
    dist = 100 if is_immortal(ch) else getattr(ch, "skill_percentages", {}).get("hunt", 0)
    for cls in classes_of(ch).values():
        dist *= cls.hunt_multiplier
    if (race := ch.race_def) is not None:
        dist *= race.hunt_multiplier
    if is_kind(ch, "demon") or is_immortal(ch):
        dist = MAX_ROOMS
    return dist


def _direction(ch: Creature, direction: Direction) -> str:
    return ch.t(f"directions.{direction.name.lower()}").lower()


@command("track")
def track_cmd(character: Creature, *words: str) -> None:
    """Cerca le tracce di una creatura (serve l'abilita' `hunt`).
    usage: track <nome>
    """
    ch = character
    name = words[0] if words else ""
    prey_here = [c for c in everyone(ch.srv) if _named(c, name)] if name else []
    if not prey_here:
        ch.message(ch.t("commands.explore.track.errors.no_traces"))
        return
    dist = hunt_distance(ch)
    if dist == 0:
        return
    ch.hunt_dist, ch.hunting = dist, None
    found: list[Creature] = []

    def has_prey(room: Room) -> bool:
        hit = next((c for c in room.characters_present if _named(c, name)), None)
        if hit is not None:
            found.append(hit)
        return hit is not None

    way = find_path(ch.room, has_prey, dist, in_zone=max_level(ch) < MIN_GLOB_TRACK_LEV, thru_doors=True)
    set_wait(ch, violence_pulses(ch))
    if way is None:
        ch.message(ch.t("commands.explore.track.errors.no_traces"))
    elif is_dark(ch.room):
        ch.message(ch.t("commands.explore.track.errors.dark"))
    else:
        ch.hunting = found[0]
        ch.message(ch.t("commands.explore.track.player.trace", direction=_direction(ch, way)))


def follow_trace(ch: Creature) -> None:
    """Richiamato quando si guarda la stanza: continua la caccia, dice dove va la preda, e la finisce quando la
    si trova o si perde la traccia."""
    prey = ch.hunting
    if prey is None:
        return
    way = find_path(ch.room, lambda r: r is prey.room, ch.hunt_dist, in_zone=max_level(ch) < MIN_GLOB_TRACK_LEV)
    if ch.room is prey.room:
        ch.message(ch.t("commands.explore.track.player.found"))
    elif way is None:
        ch.message(ch.t("commands.explore.track.player.lost"))
    else:
        ch.message(ch.t("commands.explore.track.player.faint", direction=_direction(ch, way)))
        return
    ch.hunting, ch.hunt_dist = None, 0
