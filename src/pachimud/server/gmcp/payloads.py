"""Payload dei pacchetti GMCP che il server invia al client (`Room.Info`, `Char.Vitals`, `Char.Status`)."""

from typing import TYPE_CHECKING

from . import schemas

if TYPE_CHECKING:
    from pachimud.character.character import Character
    from pachimud.zone.room.room import Room

SHORT_DIRECTIONS = {"NORTH": "n", "EAST": "e", "SOUTH": "s", "WEST": "w", "UP": "u", "DOWN": "d"}
"""Le direzioni nei pacchetti GMCP sono le lettere, come nei plugin delle mappe dei client."""


def room_info(room: "Room") -> schemas.RoomInfo:
    """`Room.Info`: stanza corrente, con le sole uscite che portano da qualche parte."""
    return schemas.RoomInfo(
        vnum=room.vnum,
        name=room.name,
        zone=room.zone.name if room.zone else "",
        terrain=room.sector_type.name.lower(),
        exits={
            SHORT_DIRECTIONS[direction.name.upper()]: exit_.target_vnum
            for direction, exit_ in room.exits.items()
            if exit_.target_vnum is not None
        },
    )


def char_vitals(character: "Character") -> schemas.CharVitals:
    """`Char.Vitals`: punti ferita e mana (il movimento non esiste ancora)."""
    return schemas.CharVitals(
        hp=character.hit_points_current,
        maxhp=character.hit_points_max,
        mp=character.mana_current,
        maxmp=character.mana_max,
        mvs=character.move_current,
        maxmvs=character.move_max,
    )


def char_status(character: "Character") -> schemas.CharStatus:
    """`Char.Status`; `next_xp` e' l'esperienza che manca al livello successivo (0 senza classe o al massimo)."""
    cls = character.player_class
    return schemas.CharStatus(
        next_xp=cls.exp_to_next_level(character.level, character.experience) if cls else 0,
        name=character.name,
        level=character.level,
        gold=character.gold,
        xp=character.experience,
    )
