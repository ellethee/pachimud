"""Armi da lancio e proiettili (lancio, tiro lungo una linea di stanze,
la ricerca del bersaglio in linea retta; il giro dei mob che corrono verso chi ha sparato, `charging`).

Un proiettile vola in linea retta per le stanze di una direzione (solo attraverso uscite libere, nella stessa zona e con
l'uscita di ritorno, come `clearpath`); colpisce o manca chi e' nella stanza che attraversa. Il colpo non fa entrare in
combattimento chi spara; un mob colpito (o mancato) da lontano corre verso di lui."""

from __future__ import annotations

from random import randint
from typing import TYPE_CHECKING, Any, NamedTuple

from pachimud.character.enums import Position
from pachimud.common.helpers.dice import roll
from pachimud.common.helpers.target import get_character_target
from pachimud.config.balance import balance
from pachimud.fight import combat
from pachimud.zone.room.enums import Direction
from pachimud.zone.room.room import can_see
from pachimud.zone.room.enums import DoorFlag
from pachimud.fight.hatred import add_hated

if TYPE_CHECKING:
    from pachimud.server.pachimud_server import PachimudServer
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object
    from pachimud.zone.room.room import Room

DIRECTION_WORDS = ("north", "east", "south", "west", "up", "down")
"""Le direzioni nell'ordine dei numeri (0-5), come `Direction`."""


class Linear(NamedTuple):
    """Il risultato di `find_linear`: la creatura trovata (o `None`), a quante stanze e in che direzione (`None`: nella stanza)."""

    target: Creature | None
    range: int
    direction: Direction | None


def _keywords(creature: Creature) -> list[str]:
    return (getattr(creature, "keywords", None) or creature.name).lower().split()


def _find_in(room: Room, viewer: Creature, name: str) -> Creature | None:
    """La prima creatura di `room` che `viewer` vede e che ha una parola chiave che inizia per `name`."""
    name = name.lower()
    return next((c for c in room.characters_present if c is not viewer and can_see(viewer, c)
                 and any(k.startswith(name) for k in _keywords(c))), None)


def direction_of(ch: Creature, word: str) -> Direction | None:
    """La direzione indicata da `word` (anche abbreviata, in inglese o nella lingua di `ch`), o `None`."""
    from pachimud.command.explore_skills import _direction  # in funzione: rompe un ciclo di import

    index = _direction(ch, word)
    return None if index is None else Direction(index)


def find_linear(ch: Creature, words: tuple[str, ...]) -> Linear | None:
    """`<creatura>` nella stanza di `ch`, oppure `<direzione> [at] <creatura>` in linea retta per le stanze
    di quella direzione. `None` se la prima parola non e' ne' una creatura qui ne' una direzione."""
    from pachimud.command.explore_skills import clear_path  # in funzione: rompe un ciclo di import

    if not words:
        return None
    here = get_character_target(ch, words[0])  # trova anche chi cerca: serve a rifiutare "non puoi colpire te stesso"
    if here is not None:
        return Linear(here, 0, None)
    direction = direction_of(ch, words[0])
    if direction is None:
        return None
    rest = list(words[1:])
    if rest and rest[0].lower() == "at":
        rest.pop(0)
    name = rest[0] if rest else ""
    room, rng = ch.room, 0
    while True:
        rng += 1
        nxt = clear_path(room, direction)
        if nxt is None or rng > balance.combat.max_throw:
            return Linear(None, rng, direction)
        room = nxt
        if name and (found := _find_in(room, ch, name)) is not None:
            return Linear(found, rng, direction)


def can_see_linear(ch: Creature, target: Creature) -> tuple[Direction, int] | None:
    """`can_see_linear`: la direzione e la distanza (fino a `balance.combat.see_range`) a cui `ch` vede `target` in linea retta, o `None`."""
    from pachimud.command.explore_skills import clear_path  # in funzione: rompe un ciclo di import

    for direction in Direction:
        room, rng = ch.room, 0
        while rng < balance.combat.see_range:
            rng += 1
            nxt = clear_path(room, direction)
            if nxt is None:
                break
            room = nxt
            if target in room.characters_present and can_see(ch, target):
                return direction, rng
    return None


def max_range(ch: Creature, item: Object) -> int:
    """La portata in stanze di `item` lanciato da `ch` (`throw_weapon`): cresce con la Forza e cala con il peso; un
    proiettile sparato da un arco ne ha in piu' (`range_bonus`)."""
    weight = item.weight
    size = 3 if weight > 100 else 2 if weight > 25 else 1 if weight > 5 else 0
    strength = ch.strength or 12
    rng = ((strength - 3) // 8 + 2) if strength < 19 else (strength // 8 + 2)
    rng //= size + 1
    bow = ch.equipped.get(combat.ObjectWearPosition.WIELD)
    if item.proto.object_type == "MISSILE" and bow is not None and bow.proto.object_type == "FIREWEAPON":
        rng += getattr(bow.proto, "range_bonus", 0)
    return rng


def _echo(room: Room, key: str, exclude: tuple[Creature, ...] = (), **params: Any) -> None:
    room.echo(f"fight.ranged.{key}", exclude=exclude, **params)


def _breaks(item: Object) -> bool:
    """Un proiettile (o un'arma lanciata, `break_chance`) si spezza con la probabilita' `break_chance`
    (`number(1, 100) < value[0]`)."""
    return item.proto.object_type in ("MISSILE", "WEAPON") and randint(1, 100) < getattr(item.proto, "break_chance", 0)


def throw_weapon(item: Object, direction: Direction | None, target: Creature, ch: Creature) -> None:
    """`throw_weapon`: `item` (gia' tolto a `ch`) vola verso `target`: colpisce o manca chi trova nelle stanze che attraversa,
    si spezza (un proiettile) o cade a terra dove finisce."""
    from pachimud.command.explore_skills import clear_path  # in funzione: rompe un ciclo di import

    rng_max = max_range(ch, item)
    name = item.short_description
    if rng_max == 0:
        ch.qrm(to_me="fight.ranged.lands_short.you", to_room="fight.ranged.lands_short.room", params={"obj": name})
        ch.room.objects_present.append(item)
        return
    room, rng = ch.room, 0
    while rng < rng_max:
        there = target in room.characters_present
        if there and range_hit(ch, target, rng, item, direction, rng_max):
            if _breaks(item):
                _echo(room, "breaks", obj=name)
            else:
                room.objects_present.append(item)  # resta a terra anche se il bersaglio muore
            return
        if direction is None:
            break
        nxt = clear_path(room, direction)
        if nxt is None:
            key = "wall_far" if rng > 1 else "wall_near"
            if _breaks(item):
                _echo(room, f"{key}.break", obj=name, direction=DIRECTION_WORDS[direction.opposite])
            else:
                _echo(room, f"{key}.drop", obj=name, direction=DIRECTION_WORDS[direction.opposite])
                room.objects_present.append(item)
            return
        if not there and room is not ch.room:
            _echo(room, "flies_by", obj=name, direction=DIRECTION_WORDS[direction.opposite])
        room = nxt
        rng += 1
    _echo(room, "falls", obj=name)
    room.objects_present.append(item)


def throw_object(item: Object, direction: Direction, start: Room) -> None:
    """`throw_object`: un oggetto lanciato senza bersaglio vola finche' trova un'uscita libera (al massimo `balance.combat.max_throw` stanze)
    e si ferma contro una parete (o atterra se arriva lontano)."""

    room, distance = start, 0
    came_from = DIRECTION_WORDS[direction.opposite]
    name = item.short_description
    while distance < balance.combat.max_throw:
        exit_ = room.exits.get(direction)
        target = exit_.target_room if exit_ else None
        if exit_ is None or target is None or target.is_void or exit_.door_flag != DoorFlag.NONE and not exit_.is_open:
            break
        if distance:
            _echo(room, "object_flies_from", obj=name, direction=came_from)
            _echo(room, "object_flies_to", obj=name, direction=DIRECTION_WORDS[direction])
        distance += 1
        if item in room.objects_present:
            room.objects_present.remove(item)
        room = target
        room.objects_present.append(item)
    if distance == balance.combat.max_throw:
        _echo(room, "object_lands", obj=name, direction=came_from)
    else:
        _echo(room, "object_wall", obj=name, direction=came_from)


def _reaction(ch: Creature, target: Creature, rng: int, missed: bool) -> None:
    """Un mob colpito o mancato da lontano: nella stessa stanza risponde al colpo, altrimenti (una volta su due se e' stato
    mancato) si arrabbia e comincia a correre verso `ch` (`specials.charging`). Un giocatore non reagisce."""
    if not target.is_mob or target.is_dead:
        return
    if rng == 0:
        combat.hit(target, ch)
        return
    if target.charging is not None or target.fighting is not None or target.position <= Position.STUNNED:
        return
    if missed and randint(1, 2) != 1:
        return
    seen = can_see_linear(target, ch)
    if seen is None:
        return

    add_hated(target, ch)  # si ricorda di chi gli ha sparato
    target.position = Position.STANDING
    target.room.echo("fight.ranged.annoyed", exclude=[target], player=target.name, player_gender=target.gender)
    target.charging, target.charge_dir = ch, int(seen[0])


def _range_thac(ch: Creature, target: Creature, rng: int, rng_max: int) -> int:
    """Il THAC0 di un tiro da lontano: senza il bonus di Forza di `hit`, peggiore con la distanza e contro chi e' seduto o a riposo."""
    thac = combat.thac0(ch, target)
    if ch.strength:
        thac += combat.tables(ch).tohit(ch.strength)
    thac += 20 * rng // rng_max if rng_max else 0
    if target.position == Position.SITTING:
        thac += 7
    elif target.position == Position.RESTING:
        thac += 10
    return thac


def _range_miss(ch: Creature, target: Creature, rng: int, name: str, key: str | None) -> None:
    """Un tiro a vuoto: i messaggi (`key` e' la direzione di provenienza, se da un'altra stanza) e, se il bersaglio e' sveglio, la sua reazione."""
    if key:
        _echo(target.room, "miss_far", obj=name, target=target.name, direction=key)
        ch.message(ch.t("fight.ranged.miss_you", obj=name, target=target.name))
    else:
        _echo(target.room, "miss_near", obj=name, target=target.name)
    if combat.awake(target):
        if key:
            target.message(target.t("fight.ranged.dodge_far", obj=name, direction=target.t(f"directions.{key}")))
        else:
            target.message(target.t("fight.ranged.dodge_near", player=ch.name, obj=name))
        _reaction(ch, target, rng, True)


def range_hit(ch: Creature, target: Creature, rng: int, missile: Object, direction: Direction | None, rng_max: int) -> bool:
    """`range_hit`: tiro per colpire (come `hit`, ma piu' difficile con la distanza, `20 * rng / max_range`, e senza il bonus di
    Forza) e danno dei dadi del proiettile (per un'arma lanciata, il triplo). Ritorna se ha colpito."""
    thac = _range_thac(ch, target, rng, rng_max)
    die = randint(1, 20)
    ac = combat.armor_class(target)  # in decimi, come `hit_or_miss`: la Destrezza (anch'essa in decimi) si somma prima di dividere
    if combat.awake(target) and target.dexterity:
        ac += combat.tables(target).defensive(target.dexterity)
    ac = max(-10, int(ac / 10))
    key = DIRECTION_WORDS[direction.opposite] if rng > 0 and direction is not None else None
    name = missile.short_description
    if die < 20 and (die == 1 or thac - die > ac):  # mancato
        _range_miss(ch, target, rng, name, key)
        return False
    count, size = missile.weapon_dice
    dam = max(1, roll(count, size))
    if missile.proto.object_type != "MISSILE":
        dam *= 3
    add_hated(target, ch)  # prima di `damage`, che da una stanza PEACEFUL non fa nulla
    if key:
        _echo(target.room, "hit_far", exclude=(target,), obj=name, target=target.name, direction=key)
        target.message(target.t("fight.ranged.hit_victim_far", obj=name, direction=target.t(f"directions.{key}")))
    else:
        _echo(target.room, "hit_near", exclude=(target,), obj=name, target=target.name)
        target.message(target.t("fight.ranged.hit_victim_near", obj=name))
    if ch.room is not target.room:
        ch.message(ch.t("fight.ranged.hit_you", obj=name, target=target.name))
    combat.damage(ch, target, dam, attack="strike", ranged=True)
    if target.is_dead or target.hit_points_current < 1:
        return True
    if ch.room is not target.room:
        combat._weapon_spell(ch, target, missile, ranged=True)
    if target.position != Position.FIGHTING and target.position > Position.STUNNED and target.is_mob:
        _reaction(ch, target, rng, False)
    return True


def charge_tick(srv: PachimudServer) -> None:
    """Il giro `charging` di `perform_violence`: un mob arrabbiato corre fino a due stanze in linea retta verso chi gli ha
    sparato; se lo raggiunge lo attacca, se la strada finisce lo cerca ancora in linea retta, altrimenti rinuncia."""
    from pachimud.command.explore_skills import clear_path  # in funzione: rompe un ciclo di import
    from pachimud.fight.combat import has_flag  # in funzione: rompe un ciclo di import

    for mob in list(srv.mobs.values()):
        prey = mob.charging
        if prey is None or has_flag(mob, "NOCHASE") or mob.is_dead:
            continue
        if prey.is_dead or prey.room.is_void:
            mob.charging, mob.charge_dir = None, -1
            continue
        moves, caught = 0, 0
        while moves < 2 and not caught:
            if mob.room is prey.room:
                caught = 1
                break
            direction = Direction(mob.charge_dir)
            nxt = clear_path(mob.room, direction)
            if nxt is None:
                caught = 2
                break
            mob.move_to_room(nxt.vnum, DIRECTION_WORDS[direction])
            moves += 1
        if mob.room is prey.room:
            caught = 1
        if caught == 1:
            mob.room.echo("fight.ranged.charge_sees", exclude=[mob, prey], player=mob.name, target=prey.name)
            prey.message(prey.t("fight.ranged.charge_sees_you", player=mob.name))
            combat.hit(mob, prey)
            if not mob.is_dead:
                mob.charging, mob.charge_dir = None, -1
        elif caught == 2:
            seen = can_see_linear(mob, prey)
            if seen is not None:
                mob.charge_dir = int(seen[0])
            else:
                mob.charging, mob.charge_dir = None, -1
                mob.room.echo("fight.ranged.charge_gives_up", exclude=[mob], player=mob.name, player_gender=mob.gender)
