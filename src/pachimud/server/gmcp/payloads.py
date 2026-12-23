"""Payload dei pacchetti GMCP che il server invia a ogni client (`Room.Info`, `Char.Vitals`, `Char.Status`)."""

from typing import TYPE_CHECKING

from pachimud.character.race.enums import ResistanceFlags
from pachimud.character.saving import max_level
from pachimud.fight.immunity import holds_immune
from pachimud.weather.calendar import calendar
from pachimud.fight.combat import armor_class, tables
from pachimud.character.equipment import equip_bonus, mods_mask
from pachimud.character.enums import Sex
from pachimud.zone.room.enums import DoorFlag

from . import schemas

if TYPE_CHECKING:
    from pachimud.character.character import Character
    from pachimud.character.creature import Creature
    from pachimud.weather.clock import GameTime
    from pachimud.zone.room.room import Exit, Room

SHORT_DIRECTIONS = {"NORTH": "n", "EAST": "e", "SOUTH": "s", "WEST": "w", "UP": "u", "DOWN": "d"}
"""Le direzioni nei pacchetti GMCP sono le lettere, come nei plugin delle mappe dei client."""


def _hidden(exit_: "Exit") -> bool:
    """Una porta segreta chiusa non si vede: come nel testo della stanza (`Room.show_exits`)."""
    return exit_.door_flag != DoorFlag.NONE and not exit_.is_open and exit_.is_secret


def _door_state(exit_: "Exit") -> str | None:
    """`open`, `closed` o `locked` per un'uscita con porta; `None` senza porta."""
    if exit_.door_flag == DoorFlag.NONE:
        return None
    return "open" if exit_.is_open else "locked" if exit_.is_locked else "closed"


def room_info(room: "Room") -> schemas.RoomInfo:
    """`Room.Info`: stanza corrente, con le sole uscite che portano da qualche parte e che si vedono."""
    shown = {d: e for d, e in room.exits.items() if e.target_vnum is not None and not _hidden(e)}
    return schemas.RoomInfo(
        num=room.vnum,
        name=room.name,
        area=room.zone.name if room.zone else "",
        environment=room.sector_type.name.lower(),
        details=[flag.lower() for flag in room.flags],
        exits={SHORT_DIRECTIONS[d.name.upper()]: e.target_vnum for d, e in shown.items() if e.target_vnum is not None},
        doors={SHORT_DIRECTIONS[d.name.upper()]: state for d, e in shown.items() if (state := _door_state(e))},
    )


def _next_level_percent(character: "Character") -> int:
    """Percentuale dell'esperienza gia' fatta fra l'inizio del livello e il successivo; 0 senza classe, senza tabella o al massimo."""
    table = character.player_class.exp_per_level if character.player_class else []
    if character.level + 1 >= len(table):
        return 0
    start, end = table[character.level], table[character.level + 1]
    return max(0, min(100, 100 * (character.experience - start) // max(1, end - start)))


def char_vitals(character: "Character") -> schemas.CharVitals:
    """`Char.Vitals`: punti ferita, mana, movimento (`ep`, come `endurance` nei MUD IRE, e `mv` con lo stesso valore) e progresso verso il livello (`nl`)."""
    return schemas.CharVitals(
        hp=character.hit_points_current,
        maxhp=character.hit_points_max,
        mp=character.mana_current,
        maxmp=character.mana_max,
        ep=character.move_current,
        maxep=character.move_max,
        mv=character.move_current,
        maxmv=character.move_max,
        nl=_next_level_percent(character),
    )


def hit_bonus(ch: "Creature") -> int:
    """Il bonus al colpire: dalla forza, dagli effetti e dagli oggetti."""
    return (tables(ch).tohit(ch.strength) if ch.strength else 0) + sum(m.get("hitroll", 0) for m in ch.affect_mods.values()) + equip_bonus(ch, "HITROLL", "HITNDAM")


def damage_bonus(ch: "Creature") -> int:
    """Il bonus al danno: dalla forza, dagli effetti e dagli oggetti."""
    return (tables(ch).todam(ch.strength) if ch.strength else 0) + sum(m.get("damroll", 0) for m in ch.affect_mods.values()) + equip_bonus(ch, "DAMROLL", "HITNDAM")


def char_status(character: "Character") -> schemas.CharStatus:
    """`Char.Status`; `next_xp` e' l'esperienza che manca al livello successivo (negativa se l'ha gia' superata, 0 senza classe o al massimo)."""
    cls = character.player_class
    return schemas.CharStatus(
        next_xp=cls.exp_to_next_level(character.level, character.experience) if cls else 0,
        name=character.name,
        level=character.level,
        max_level=max_level(character),
        gold=character.gold,
        xp=character.experience,
        position=character.position.name.lower(),
        alignment=character.alignment,
        armor_class=armor_class(character),
        hitroll=hit_bonus(character),
        damroll=damage_bonus(character),
        hunger=character.hunger,
        thirst=character.thirst,
        drunk=character.drunk,
    )


def char_name(character: "Character") -> schemas.CharName:
    """`Char.Name`: il nome e il nome con il titolo."""
    return schemas.CharName(name=character.name, fullname=f"{character.name} {character.title}".strip())


def char_info(character: "Character") -> schemas.CharInfo:
    """`Char.Info`: razza, classe, sesso e clan (gli id sono neutri, i nomi sono quelli del gioco)."""
    race, cls = character.race, character.player_class
    return schemas.CharInfo(
        name=character.name, race=character.race_id or "", race_name=race.name if race else "", **{"class": character.class_id or ""},
        class_name=cls.name if cls else "", sex="male" if character.sex == Sex.MALE else "female" if character.sex == Sex.FEMALE else "neutral",
        clan=character.clan_id,
    )


def char_attributes(character: "Character") -> schemas.CharAttributes:
    """`Char.Attributes`: i sei punteggi."""
    return schemas.CharAttributes(**{"str": character.strength, "int": character.intelligence}, wis=character.wisdom, dex=character.dexterity,
                                  con=character.constitution, cha=character.charisma)


def _ids(mask: ResistanceFlags) -> list[str]:
    """Gli id in minuscolo dei bit accesi (`fire`, `cold`...), senza i posti riservati."""
    return [f.name.lower() for f in ResistanceFlags if f in mask and f.name and not f.name.startswith("UNUSED")]


def char_resistances(character: "Character") -> schemas.CharResistances:
    """`Char.Resistances`: resistenze e immunita' della razza, degli oggetti indossati e degli effetti attivi (solo i bit che PachiMud conosce)."""
    race = character.race_def
    resist = ResistanceFlags((int(race.resistance) if race else 0) | mods_mask(character, "immune"))
    immune = ResistanceFlags((int(race.immunity) if race else 0) | mods_mask(character, "m_immune"))
    return schemas.CharResistances(resist=_ids(resist), immune=_ids(immune) + (["haste_slow"] if holds_immune(character) else []))


def _phase(hour: int, month: int) -> str:
    """`night`, `dawn` (l'ora dell'alba), `morning` (fino a mezzogiorno), `afternoon`, `evening` (l'ultima ora di luce)."""
    sunrise, sunset = calendar.sun_hours(month)
    if not sunrise <= hour < sunset:
        return "night"
    return "dawn" if hour == sunrise else "morning" if hour < calendar.hours_per_day // 2 else "evening" if hour == sunset - 1 else "afternoon"


def world_clock(now: "GameTime", month_name: str) -> schemas.WorldClock:
    """`World.Clock`: l'ora di gioco (giorno e mese da 1; `month_name` e' il nome del mese nella lingua del giocatore)."""
    return schemas.WorldClock(hour=now.hours, day=now.day + 1, month=now.month + 1, mon=month_name, year=now.year, phase=_phase(now.hours, now.month))


SKIES = ("clear", "cloudy", "rain", "lightning")
"""I nomi di `weather.state.SKY_*` nell'ordine: `World.Sky.sky`."""
