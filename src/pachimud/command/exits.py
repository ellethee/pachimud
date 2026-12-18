"""Uscite speciali: le porte che si aprono con `pull`, `push`, `lift`, `turn`, `twist`, `dig` e `cut`
e basta e le uscite da scalare con `climb` e basta."""

from __future__ import annotations

from random import randint
from typing import Any

from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.config.balance import balance
from pachimud.fight.combat import learn_from_mistake, set_wait, violence_pulses
from pachimud.object.enums import ObjectWearPosition
from pachimud.zone.room.enums import Direction, SectorType
from pachimud.zone.room.room import Exit

from .actions_doors_containers import GROUP as ACTIONS
from .actions_doors_containers import _announce_other_side, find_door_target
from .fight_skills import _learned
from .registry import command

GROUP = "exits"
GROUP_DESCRIPTION = "Uscite speciali"
COMMON = f"commands.{GROUP}.common"
TOOLS = {"dig": "DIG", "cut": "SCYTHE"}
"""Gli attrezzi che servono a `dig` e a `cut`, in mano o impugnati."""


def _has_tool(ch: Creature, flag: str) -> bool:
    """L'oggetto in mano o l'arma impugnata ha il flag `flag`."""
    items = (ch.equipped.get(ObjectWearPosition.HOLD), ch.equipped.get(ObjectWearPosition.WIELD))
    return any(o is not None and flag in {f.upper() for f in o.proto.extra_flags} for o in items)


def _words(ch: Creature, cmd: str, door: Exit) -> dict[str, Any]:
    """Parametri dei messaggi: verbo alla terza persona e alla seconda, articoli e nome della porta.
    shortcut: verbo e articoli sono nella lingua di chi agisce anche per gli spettatori; servirebbe una chiave per ciascuno."""
    gender = "male" if door.is_male else "female"
    return {
        "verb": ch.t(f"{COMMON}.verbs.{cmd}.third"), "you_verb": ch.t(f"{COMMON}.verbs.{cmd}.second"),
        "art": ch.t(f"{COMMON}.article.{gender}"), "indef": ch.t(f"{COMMON}.indefinite.{gender}"),
        "door": door.door_name or "",
    }


def _say(ch: Creature, to_me: str | None, to_room: str, direction: Direction, **words: Any) -> None:
    """Il messaggio per chi agisce e quello per la stanza, con la direzione tradotta per ciascuno."""
    name = direction.name.lower()
    if to_me:
        ch.message(ch.t(to_me, direction=ch.t(f"{COMMON}.dirs_to.{name}"), **words))
    ch.room.echo(to_room, exclude=[ch], actor=ch, player=ch.name, direction=name, **words)


def open_exit(ch: Creature, cmd: str, word: str | None, direction: str | None) -> None:
    """La porta che si apre con `cmd` si apre se e' chiusa e si richiude (tranne con `dig` e `cut`, che non si
    richiudono); `dig` e `cut` vogliono l'attrezzo e non badano alla serratura, gli altri comandi no."""
    if not word:
        ch.message(ch.t(f"{COMMON}.errors.what", verb=ch.t(f"{COMMON}.verbs.{cmd}.infinitive")))
        return
    door = find_door_target(ch, f"commands.{GROUP}.{cmd}", word, direction)
    if door is None:
        return
    if not isinstance(door, Exit) or door.door_flag.name == "NONE":
        ch.message(ch.t(f"{COMMON}.errors.impossible"))
        return
    if door.open_cmd != cmd:
        ch.message(ch.t(f"{COMMON}.errors.elsewhere"))
        return
    words, gender = _words(ch, cmd, door), "male" if door.is_male else "female"
    if not door.is_closed:
        if cmd in TOOLS:
            ch.message(ch.t(f"{COMMON}.errors.nothing_more_{cmd}"))
            return
        door.is_open = False
        if back := door.back:
            back.is_open = False
        _say(ch, f"{COMMON}.player.close", f"{COMMON}.room.close{'_secret' if door.is_secret else ''}", door.direction, **words)
        return
    if cmd in TOOLS and not _has_tool(ch, TOOLS[cmd]):
        ch.message(ch.t(f"{COMMON}.errors.tool"))
        if not door.is_secret:
            _say(ch, None, f"{COMMON}.room.bare_hands_{gender}", door.direction, **words,
                 verb_inf=ch.t(f"{COMMON}.verbs.{cmd}.infinitive"))
        return
    if cmd not in TOOLS and door.is_locked:
        ch.message(ch.t(f"{COMMON}.errors.locked_{gender}"))
        return
    door.is_open = True
    if back := door.back:
        back.is_open = True
        _announce_other_side(f"commands.{ACTIONS}.open", door, back)
    _say(ch, f"{COMMON}.player.open", f"{COMMON}.room.open{'_secret' if door.is_secret else ''}", door.direction, **words)


def _direction(ch: Creature, word: str | None) -> Direction | None:
    """La direzione indicata da `word` (nome inglese o localizzato, anche iniziale)."""
    wanted = (word or "").lower()
    return next((d for d in Direction if wanted and any(
        n.startswith(wanted) for n in (d.name.lower(), ch.t(f"directions.{d.name.lower()}").lower()))), None)


@command("pull")
def pull_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Tira qualcosa per aprire (o richiudere) un passaggio."""
    open_exit(character, "pull", word, direction)


@command("push")
def push_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Spinge qualcosa per aprire (o richiudere) un passaggio."""
    open_exit(character, "push", word, direction)


@command("lift")
def lift_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Solleva qualcosa per aprire (o richiudere) un passaggio."""
    open_exit(character, "lift", word, direction)


@command("turn")
def turn_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Gira qualcosa per aprire (o richiudere) un passaggio."""
    open_exit(character, "turn", word, direction)


@command("twist")
def twist_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Svita qualcosa per aprire (o richiudere) un passaggio."""
    open_exit(character, "twist", word, direction)


@command("dig")
def dig_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Scava con l'attrezzo adatto per aprire un passaggio."""
    open_exit(character, "dig", word, direction)


@command("cut")
def cut_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Taglia con l'attrezzo adatto per aprire un passaggio."""
    open_exit(character, "cut", word, direction)


def _slip(ch: Creature, direction: Direction, target_vnum: int) -> None:
    """Si cade (1d6 danni, il doppio verso il basso, dove si cade anche nella stanza di sotto) e si resta seduti."""
    damage = randint(1, 6)
    if direction == Direction.DOWN:
        damage += randint(1, 6)
        ch.qrm(to_me="skill:climb.player.slip_down", to_room="skill:climb.room.slip_down", params={})
        ch.move_to_room(target_vnum, "down")
    else:
        ch.qrm(to_me="skill:climb.player.fall", to_room="skill:climb.room.fall", params={})
    ch.hit_points_current = 1 if damage > ch.hit_points_current else ch.hit_points_current - damage
    ch.position = Position.SITTING


@command("climb")
def climb_cmd(character: Creature, word: str | None = None, *_: str) -> None:
    """Scala un'uscita ripida (`EX_CLIMB`) nella direzione indicata, con l'abilita' `climb`."""
    ch = character
    if ch.move_max and ch.move_current < balance.movement.climb_cost:
        ch.message(ch.t("skill:climb.errors.tired"))
    elif ch.mounted_on:
        ch.message(ch.t("skill:climb.errors.mounted"))
    elif (direction := _direction(ch, word)) is None or (door := ch.room.exits.get(direction)) is None or not door.climb \
            or not door.target_vnum:
        ch.message(ch.t("skill:climb.errors.way"))
    elif direction == Direction.UP and getattr(door.target_room, "sector_type", None) == SectorType.FLYING \
            and not ch.is_affected("FLYING"):
        ch.message(ch.t("skill:climb.errors.no_way"))
    elif door.is_closed:
        ch.message(ch.t("skill:climb.errors.way"))
    else:
        name = direction.name.lower()
        ch.message(ch.t("skill:climb.player.try", direction=ch.t(f"directions.{name}")))
        ch.room.echo("skill:climb.room.try", exclude=[ch], actor=ch, player=ch.name, direction=name)
        if ch.move_max:
            ch.move_current -= balance.movement.climb_cost
        learned = _learned(ch, "climb")
        if not learned:
            ch.message(ch.t("skill:climb.errors.nuances"))
            _slip(ch, direction, door.target_vnum)
        elif randint(1, 100) > learned:
            _slip(ch, direction, door.target_vnum)
            learn_from_mistake(ch, "climb", 95)
        else:
            ch.move_to_room(door.target_vnum, name)
            set_wait(ch, violence_pulses(ch) * 3)
            if ch.move_max:
                ch.move_current = max(0, ch.move_current - balance.movement.climb_cost)
