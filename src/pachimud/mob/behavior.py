"""I mob che vivono nel mondo.

Un mob sveglio e libero (non combatte, non segue nessuno, non e' comandato da un immortale) a ogni giro dei mob puo':
- aiutare chi e' dei suoi che combatte nella stanza e, se `GUARDIAN`, difendere il padrone;
- raccogliere gli oggetti a terra se e' `SCAVENGER`, non in una stanza `PEACEFUL`;
- vagare se non e' `SENTINEL`, o tornare alla stanza del reset se e' un `SENTINEL` spostato;
- inseguire chi e' fuggito da lui (`mobs.hunting`, di serie solo col flag `HUNTING`);
- fuggire, col flag `AFRAID`, da un giocatore molto piu' forte (`mobs.afraid_levels`);
mentre combatte impugna l'arma migliore. Gli interruttori sono in `mobs:` di `pachimud.yaml`.

Scelte volute: i mob fissi (negozianti, banchieri, locandieri, maestri) non vagano mai
anche se il costruttore ha dimenticato `SENTINEL`; un mob non attraversa porte chiuse (nemmeno quelle non chiuse a chiave
ai mob umanoidi); uno `SCAVENGER` non frugra' nei cadaveri.

shortcut: la raccolta non controlla che il mob veda l'oggetto (buio); `wear all` degli scavenger
indossa quello che trova senza scegliere il migliore."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from functools import lru_cache
from random import choice, randint
from typing import TYPE_CHECKING, Any

from pachimud.common.helpers.online import online_characters
from pachimud.character.enums import Position
from pachimud.character.riding import is_humanoid
from pachimud.character.saving import max_level, no_hassle
from pachimud.config.schema.pachimud import MobsConfig
from pachimud.fight.breath import in_group
from pachimud.fight.hatred import same_clan
from pachimud import spec
from pachimud.object.enums import ObjectWearPosition
from pachimud.zone.pathfinding import find_path
from pachimud.zone.room.enums import DoorFlag, SectorType
from pachimud.zone.room.room import can_see
from pachimud.config import tables
from pachimud.content.flags import ALIASES, FlagsFile
from pachimud.command.movement import terrain_error
from pachimud.command.movement import move
from pachimud.character import ego
from pachimud.character import equipment as eq
from pachimud.object.trap import check_get
from pachimud.fight import combat
from pachimud.fight.combat import awake
from pachimud.hooks import AGGRESSION_SPARES
from pachimud.trigger import engine

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.mob.mob import Mob
    from pachimud.object.object import Object
    from pachimud.zone.room.enums import Direction
    from pachimud.zone.room.room import Room

log = logging.getLogger(__name__)

GOOD = 350
"""Allineamento da 350 in su."""
HOME_SEARCH_DEPTH = 1000
"""Stanze che un mob visita al massimo cercando la strada di casa o della preda."""
HUNT_ROUNDS = 12
"""Giri dei mob di un inseguimento quando il server non ha configurazione (2 tick da 60 s, un giro ogni 10)."""
WATER = {SectorType.WATER_SWIM, SectorType.WATER_NOSWIM, SectorType.UNDERWATER}
_FIXTURE_FIELDS = ("shop", "is_banker", "postmaster", "receptionist", "teaches_class_ids", "teaches_skill_ids")


def settings(srv: Any) -> MobsConfig:
    """La sezione `mobs:` della configurazione del server (quella di default se il server non ne ha una, come nei test)."""
    cfg = getattr(getattr(srv, "cfg", None), "mobs", None)
    return cfg if isinstance(cfg, MobsConfig) else MobsConfig()


@lru_cache(maxsize=8192)
def _canonical(kind: str, flags: tuple) -> frozenset[str]:
    """I flag `flags` (di una stanza o di un mob) col nome canonico: maiuscoli, con `_` e senza alias. In cache: la chiave e' la
    tupla dei flag, quindi un cambio di flag dà un'altra chiave; si svuota quando si ricarica il catalogo dei flag (gli alias)."""
    aliases = ALIASES[kind]
    names = [str(f).upper().replace("-", "_") for f in flags]
    return frozenset(aliases.get(name) or name for name in names)


tables.register("flags", FlagsFile, lambda _table: _canonical.cache_clear())


def _flags(thing: Any) -> frozenset[str]:
    """I flag di una stanza o di un mob col nome canonico: maiuscoli, con `_` (nei YAML sono minuscoli o con `-`) e senza alias."""
    return _canonical("mob" if getattr(thing, "is_mob", False) else "room", tuple(getattr(thing, "flags", ())))


def has(thing: Any, flag: str) -> bool:
    """La stanza o il mob ha il flag `flag` (nome canonico), anche scritto in minuscolo, con `-` o con un alias."""
    return flag in _flags(thing)


def _peaceful(room: Room) -> bool:
    return "PEACEFUL" in _flags(room)


def is_fixture(mob: Mob) -> bool:
    """Un mob che sta al suo posto per mestiere: negoziante, banchiere, postino, locandiere o maestro."""
    return any(getattr(mob, field, None) for field in _FIXTURE_FIELDS) or "GUILDMASTER" in _flags(mob)


def is_free(mob: Mob, room: Room | None = None) -> bool:
    """Il mob puo' agire da solo: sveglio, in gioco, non in combattimento, non comandato (`switch`), non in sella o cavalcato,
    non affascinato, e non sta correndo verso chi gli ha sparato. `room` e' la sua stanza, se il chiamante l'ha gia' in mano."""
    room = room or mob.room
    return (
        not mob.is_dead and room is not None and not room.is_void and mob.position > Position.SLEEPING and mob.fighting is None
        and mob.player is None and mob.mounted_on is None and mob.ridden_by is None and not mob.is_affected("CHARM")
        and getattr(mob, "charging", None) is None
    )


# ---------------------------------------------------------------- vagare e tornare a casa


def _can_enter(mob: Mob, exit_: Any) -> bool:
    """Il mob puo' passare per `exit_` camminando: l'uscita porta in una stanza che esiste, senza porta chiusa ne' da scalare, non
    `NO_MOB`/`DEATH`, non fuori zona se `STAY_ZONE`, e per un pesce solo in acqua."""

    nxt = exit_.target_room
    if nxt is None or getattr(nxt, "is_void", False):
        return False
    if exit_.door_flag != DoorFlag.NONE and not exit_.is_open:
        return False
    if getattr(exit_, "climb", False) and not mob.is_affected("FLYING"):
        return False
    if _flags(nxt) & {"NO_MOB", "NO_MOB_EXT", "DEATH"}:
        return False
    if "STAY_ZONE" in _flags(mob) and nxt.zone_id != mob.room.zone_id:
        return False
    if "STAY_SECTOR" in _flags(mob) and nxt.sector_type != mob.room.sector_type:
        return False
    if (race := mob.race_def) is not None and race.aquatic and nxt.sector_type not in WATER:
        return False
    return terrain_error(mob, nxt) is None


def wander(mob: Mob) -> bool:
    """Un mob in piedi, senza `SENTINEL`, fa un passo in una direzione a caso fra quelle libere (
    con `k` uscite libere resta fermo 3 volte su `3 + k`). Ritorna se si e' mosso."""

    if mob.position != Position.STANDING or "SENTINEL" in _flags(mob) or is_fixture(mob) or mob.following is not None or getattr(mob, "tied_by", None):
        return False
    if mob.move_max and mob.move_current < 1:  # senza fiato (ogni passo costa un punto di movimento)
        return False
    here = mob.room
    pool = [d for d, e in here.exits.items() if _can_enter(mob, e)]
    if not pool or randint(1, 3 + len(pool)) <= 3:
        return False
    direction: Direction = choice(pool)
    move(mob, direction.name.lower())
    return mob.room is not here


def home_return(mob: Mob) -> bool:
    """Un `SENTINEL` fuori dalla stanza del reset va verso casa lungo la strada piu' corta; se non c'e'
    strada ci si teletrasporta con una nuvola di fumo. Ritorna se ha agito."""

    home_vnum = getattr(mob, "home_vnum", None)
    if ("SENTINEL" not in _flags(mob) and not getattr(mob, "going_home", False)) or home_vnum is None or mob.room.vnum == home_vnum or mob.following is not None:
        return False
    direction = find_path(mob.room, lambda r: r.vnum == home_vnum, HOME_SEARCH_DEPTH)
    if direction is not None:
        here = mob.room
        move(mob, direction.name.lower())
        return mob.room is not here
    if mob.srv is None or mob.srv.room(home_vnum).is_void:
        return False
    mob.room.echo("fight.alive.vanish", exclude=[mob], player=mob.name)
    mob.silent_move = True
    try:
        mob.move_to_room(home_vnum)
    finally:
        mob.silent_move = False
    mob.room.echo("fight.alive.appear", exclude=[mob], player=mob.name)
    return True


# ---------------------------------------------------------------- inseguire e aver paura


def afraid_of(mob: Mob, other: Creature) -> bool:
    """Un mob `AFRAID` (senza `NO_OPINIONS`) teme il giocatore che vede e che ha almeno `mobs.afraid_levels` livelli piu' di lui."""
    flags = _flags(mob) if mob.is_mob else frozenset()
    if "AFRAID" not in flags or "NO_OPINIONS" in flags or other.is_mob or no_hassle(other):
        return False
    return max_level(other) - mob.level >= settings(mob.srv).afraid_levels and can_see(mob, other)


def _flee_in_fear(mob: Mob) -> bool:
    """Fugge se nella stanza c'e' qualcuno che teme; ritorna se e' scappato."""
    if "AFRAID" not in _flags(mob) or mob.is_affected("CHARM") or not any(afraid_of(mob, c) for c in mob.room.characters_present):
        return False
    return combat.flee(mob)


def hunts(mob: Mob, mode: str) -> bool:
    """Il mob insegue chi gli fugge, secondo `mobs.hunting` (`mode`). `HUNTING` vale in ogni modo tranne `off`; `aggressive` e
    `all` non muovono chi sta al suo posto (`SENTINEL`, negozianti, maestri). `NOCHASE` e `WIMPY` non inseguono mai."""
    flags = _flags(mob)
    if mode == "off" or flags & {"NOCHASE", "WIMPY"} or mob.is_affected("CHARM") or mob.player is not None:
        return False
    if "HUNTING" in flags:
        return True
    if mode == "flag" or "SENTINEL" in flags or is_fixture(mob):
        return False
    return mode == "all" or bool(flags & {"AGGRESSIVE", "META_AGG"})


def start_hunt(mob: Mob, prey: Creature) -> None:
    """`prey` e' fuggita da `mob`: se il mob e' un cacciatore si mette sulle sue tracce (o ricomincia i limiti da capo)."""
    cfg = settings(mob.srv)
    if mob.is_dead or not cfg.alive or not hunts(mob, cfg.hunting):
        return
    server = getattr(mob.srv, "cfg", None)
    pulse_tick, pulse_mobile = getattr(server, "pulse_tick", 0), getattr(server, "pulse_mobile", 0)
    mob.quarry = prey
    mob.hunt_steps = cfg.hunt_distance
    mob.hunt_rounds = cfg.hunt_ticks * pulse_tick // pulse_mobile if pulse_tick and pulse_mobile else HUNT_ROUNDS


def stop_hunt(mob: Mob) -> None:
    """Rinuncia alla preda e torna verso la stanza del reset."""
    mob.quarry, mob.going_home = None, True


def chase(mob: Mob) -> bool:
    """Un passo verso la preda, o l'attacco se e' nella stanza. Rinuncia se la preda non e' piu' in gioco, se e' uscita dalla zona,
    se la strada e' chiusa o se ha finito passi o tempo. Ritorna `True` se il giro del mob e' speso cosi'."""
    prey = getattr(mob, "quarry", None)
    if prey is None:
        return False
    mob.hunt_rounds -= 1
    there = prey.room
    if there is None or there.is_void or prey not in there.characters_present or no_hassle(prey) or mob.position != Position.STANDING:
        stop_hunt(mob)
        return False
    if there is mob.room:
        if can_see(mob, prey) and not _peaceful(there):
            combat.hit(mob, prey)
        elif mob.hunt_rounds <= 0:
            stop_hunt(mob)
        return True
    way = None
    if mob.hunt_rounds >= 0 and mob.hunt_steps > 0 and there.zone_id == mob.room.zone_id and not (mob.move_max and mob.move_current < 1):
        way = find_path(mob.room, lambda r: r is there, HOME_SEARCH_DEPTH, in_zone=True)
    if way is None or not _can_enter(mob, mob.room.exits[way]):
        stop_hunt(mob)
        return False
    mob.hunt_steps -= 1
    move(mob, way.name.lower())
    return True


# ---------------------------------------------------------------- raccogliere


def _pick_up(mob: Mob, item: Object) -> bool:
    """Il mob prende `item` da terra (come `take` per un giocatore, senza messaggi a lui); ritorna se l'ha preso."""

    if not item.can_take or item.is_corpse or eq.barbarian_refuses(mob, item) or ego.refuses_gift(mob, item):
        return False
    money = item.proto.object_type == "MONEY"
    if not money and (mob.carried_number + 1 > mob.max_carry_number or mob.carried_weight + item.weight > mob.max_carry_weight):
        return False
    if check_get(mob, item):  # una trappola scattata ferma tutto
        return False
    mob.room.objects_present.remove(item)
    if money:
        mob.gold += item.gold
    else:
        mob.take(item, check=False)
    mob.room.echo("commands.actions.take.room.done", exclude=[mob], actor=mob, player=mob.name, object=item.short_description)
    return True


def scavenge(mob: Mob) -> bool:
    """4 volte su 5 prende l'oggetto piu' caro fra quelli che puo' raccogliere; altrimenti un umanoide 1 volta su 5
    prende tutto. Poi, 1 volta su 4, un umanoide indossa quello che porta. Ritorna se ha raccolto qualcosa."""

    if _peaceful(mob.room) or "SCAVENGER" not in _flags(mob):
        return False
    took = False
    objects = [o for o in mob.room.objects_present if o.can_take and not o.is_corpse and not o.is_runed]  # ai mob e' vietato raccogliere un oggetto runato (7.11)
    if objects and randint(0, 4):
        took = _pick_up(mob, max(objects, key=lambda o: o.cost))
    elif objects and is_humanoid(mob) and randint(0, 4) == 0:
        took = any([_pick_up(mob, o) for o in objects])
    if is_humanoid(mob) and mob.inventory and randint(0, 3) == 0:
        for item in list(mob.inventory):
            if (flag := eq.choose_flag(item, allow_wield=False)) is not None:
                eq.wear(mob, item, flag, silent_all=True)
    return took


# ---------------------------------------------------------------- amici e guardiani


def same_race(a: Creature, b: Creature) -> bool:
    """La stessa creatura, dello stesso gruppo o della stessa razza (senza razza vale come umano)."""
    return a is b or in_group(a, b) or (a.race_id or "human").lower() == (b.race_id or "human").lower()


def mob_friend(mob: Mob, other: Creature) -> bool:
    """Dello stesso sangue e, se il mob e' buono, buono anche lui, altrimenti un altro mob."""
    if same_clan(mob, other):
        return True
    if not same_race(mob, other):
        return False
    return other.alignment >= GOOD if mob.alignment >= GOOD else other.is_mob


def find_an_attacker(target: Creature, exclude: Creature | None = None) -> Creature | None:
    """Qualcuno nella stanza che sta combattendo `target`."""
    return next((c for c in target.room.characters_present if c is not target and c is not exclude and c.fighting is target), None)


def assist(mob: Mob) -> bool:
    """Un mob che non e' `WIMPY` e non e' in una stanza `PEACEFUL` attacca chi combatte un suo amico visibile
    nella stanza (non il suo padrone, se e' affascinato). Ritorna se ha attaccato."""

    if "WIMPY" in _flags(mob) or _peaceful(mob.room):
        return False
    friend = next((c for c in mob.room.characters_present if c is not mob and c.fighting is not None and mob_friend(mob, c)
                   and can_see(mob, c)), None)
    if friend is None:
        return False
    target = find_an_attacker(friend, exclude=mob)
    if target is None or no_hassle(target) or in_group(mob, target) or (mob.is_affected("CHARM") and mob.following is target):
        return False
    combat.hit(mob, target)
    return True


def guardian(mob: Mob) -> bool:
    """Un seguace affascinato `GUARDIAN` che vede il padrone combattere nella sua stanza attacca chi lo
    attacca, se non e' della sua razza. Ritorna se ha attaccato."""

    master = mob.following
    if "GUARDIAN" not in _flags(mob) or master is None or not mob.is_affected("CHARM") or master.room is not mob.room:
        return False
    if master.fighting is None or (target := find_an_attacker(master, exclude=mob)) is None or same_race(target, mob):
        return False
    mob.room.echo("fight.alive.guardian_shout" if is_humanoid(mob) else "fight.alive.guardian_roar", exclude=[mob],
                  actor=mob, player=mob.name, player_gender=mob.gender)
    if can_see(mob, target):
        combat.hit(mob, target)
    return True


# ---------------------------------------------------------------- arma migliore


def weapon_average(item: Object) -> float:
    """Danno medio dell'arma: i dadi piu' i suoi bonus al danno (`DAMROLL`, `HITNDAM`)."""
    count, size = item.weapon_dice
    bonus = sum(v for k, v in item.affects.items() if k.upper().removeprefix("APPLY_") in ("DAMROLL", "HITNDAM"))
    return count * (size + 1) / 2 + bonus


def better_weapon(mob: Mob) -> bool:
    """Fra l'arma impugnata, quelle che porta e quelle a terra sceglie quella con piu' danno medio; se le
    mani nude (i dadi del mob) fanno meglio la lascia. Ritorna se ha cambiato qualcosa."""

    if not is_humanoid(mob):
        return False
    wielded = mob.equipped.get(ObjectWearPosition.WIELD)
    # l'arma impugnata per prima: a parita' di danno non si cambia
    weapons = [o for o in (wielded, *mob.room.objects_present, *mob.inventory) if o is not None and o.proto.object_type == "WEAPON"]
    if not weapons:
        return False
    best = max(weapons, key=weapon_average)
    bare = mob.damage_dice_count * (mob.damage_die_size + 1) / 2 + mob.damage_bonus
    if bare > weapon_average(best):
        if wielded is not None:
            eq.remove(mob, ObjectWearPosition.WIELD)
            return True
        return False
    if best is wielded:
        return False
    if wielded is not None and not eq.remove(mob, ObjectWearPosition.WIELD):
        return False
    if best in mob.room.objects_present and not _pick_up(mob, best):
        return False
    return eq.wear(mob, best, "WIELD")


# ---------------------------------------------------------------- aggressivita'


def aggression_targets(mob: Mob) -> list[Creature]:
    """Chi un mob aggressivo attacca nella sua stanza: i giocatori (non quelli con `nohassle`; se `WIMPY` solo chi non e' sveglio,
    e non chi e' mezzo travestito che si fa credere un altro) e i mob `ANNOYING`. Un mob `META_AGG` attacca invece
    chiunque vede e non e' della sua razza o del suo gruppo, mob compresi, ma non un giocatore `nohassle`."""

    return [c for c in mob.room.characters_present if not _spared(mob, c) and _provokes(mob, c)]


def _spared(mob: Mob, c: Creature) -> bool:
    """`c` non si attacca, qualunque sia l'aggressivita' di `mob`: se stesso, `nohassle`, gruppo, clan, paura o una regola di un'estensione."""
    if c is mob or no_hassle(c) or in_group(mob, c) or same_clan(mob, c) or afraid_of(mob, c):
        return True
    return any(spare(mob, c) for spare in AGGRESSION_SPARES.values())  # es. gli invasori ignorano novizi e campioni


def _provokes(mob: Mob, c: Creature) -> bool:
    """I flag di `mob` (`META_AGG`, `AGGRESSIVE`, `WIMPY`) lo fanno attaccare `c`."""
    flags = _flags(mob)
    if "META_AGG" in flags:
        return can_see(mob, c) and not same_race(mob, c) and mob.following is not c
    if "AGGRESSIVE" not in flags or ("WIMPY" in flags and awake(c)):
        return False
    if c.is_mob:
        return "ANNOYING" in _flags(c) and can_see(mob, c)
    return not ((c.is_affected("PSYCHIC_IMPERSONATION") or c.is_affected("DISGUISE")) and randint(1, 101) > 50)


# ---------------------------------------------------------------- il giro dei mob


def noise(mob: Mob) -> bool:
    """Il mob rumoroso (`noise`): con la sua probabilita' emette il suono vicino nella sua stanza (se non e' `SILENCE`) e quello
    lontano in quelle adiacenti raggiungibili senza una porta chiusa. Ritorna se ha fatto rumore."""
    cfg = getattr(mob, "noise", None)
    if cfg is None or randint(1, 100) > cfg.chance:
        return False
    if cfg.near and "SILENCE" not in _flags(mob.room):
        for c in mob.room.characters_present:
            if c is not mob:
                c.message(cfg.near)
    if cfg.far:
        for exit_ in mob.room.exits.values():
            far = exit_.target_room
            closed = exit_.door_flag != DoorFlag.NONE and not exit_.is_open
            if far is None or far is mob.room or closed or "SILENCE" in _flags(far):
                continue
            for c in far.characters_present:
                c.message(cfg.far)
    return True


def _gone(mob: Mob) -> bool:
    """Il mob e' morto o non e' piu' in nessuna stanza (un trigger o una spec lo ha tolto di mezzo)."""
    return mob.is_dead or mob.current_room_vnum is None


def _fight_turn(mob: Mob, cfg: MobsConfig) -> None:
    """Il giro di un mob che combatte: puo' scappare per paura, esegue la sua spec `fight` e, se serve, cambia arma."""
    if _flee_in_fear(mob):
        return
    spec.run("mob", mob, "fight")
    if mob.is_dead or mob.fighting is None:
        return
    if cfg.better_weapon:
        better_weapon(mob)


def _roam(mob: Mob, cfg: MobsConfig) -> None:
    """Il giro di un mob libero in una zona sveglia: torna a casa dopo un inseguimento, raccoglie, vaga o torna alla sua stanza."""
    if getattr(mob, "going_home", False):  # dopo un inseguimento torna a casa prima di riprendere la sua vita
        if cfg.home_return and home_return(mob):
            return
        mob.going_home = False
    if cfg.scavenge:
        scavenge(mob)
    if _gone(mob) or mob.fighting is not None:
        return
    if cfg.wander and wander(mob):
        return
    if cfg.home_return:
        home_return(mob)


def _live(mob: Mob, cfg: MobsConfig, awake_zones: frozenset[int] | None = None) -> None:
    """Il giro di un solo mob: combatte (arma migliore) oppure, se e' libero, aiuta, raccoglie, e vaga o torna a casa.
    `awake_zones`: con `mobs.sleep_empty_zones` le zone con almeno un giocatore; fuori da queste il mob non vaga ne' raccoglie."""
    room = mob.room
    if mob.is_dead or room is None or room.is_void or mob.player is not None:
        return
    if mob.fighting is not None:
        _fight_turn(mob, cfg)
        return
    mob.fired_triggers.clear()  # i `hitprcnt` scattano una volta per combattimento
    if not is_free(mob, room):
        return
    if _flee_in_fear(mob) or chase(mob):
        return

    noise(mob)
    if engine.fire(mob, "random") and _gone(mob):
        return
    if spec.run("mob", mob, "pulse") or _gone(mob):
        return
    room = mob.room  # un trigger o una spec possono averlo spostato
    if cfg.assist and len(room.characters_present) > 1 and (guardian(mob) or assist(mob)):  # da solo non ha chi aiutare ne' difendere
        return
    if awake_zones is not None and room.zone_id not in awake_zones:
        return  # zona senza giocatori (`sleep_empty_zones`): niente da raccogliere ne' da cui vagare
    _roam(mob, cfg)


YIELD_EVERY = 500
"""Ogni quanti mob un giro cooperativo cede il controllo al loop (`mobile_activity_async`)."""


def _awake_zones(srv: Any) -> frozenset[int]:
    """Le zone dove c'e' almeno un giocatore (anche link dead): `mobs.sleep_empty_zones`."""
    characters = online_characters(srv)
    characters += [c for c, _ in getattr(srv, "linkdead", {}).values()]
    return frozenset(c.room.zone_id for c in characters)


def alive_steps(srv: Any) -> Iterator[None]:
    """Il giro dei mob che vivono come generatore: cede (`yield`) ogni `YIELD_EVERY` mob, cosi' chi lo guida puo' far respirare il
    loop. `alive_tick` lo esaurisce senza cedere (stessa semantica, tutto di fila)."""
    cfg = settings(srv)

    engine.new_pulse()
    try:
        engine.world_random(srv)  # `random` di stanze e oggetti
    except Exception:
        log.exception("trigger: errore nel giro random di stanze e oggetti")
    try:
        engine.run_delayed(srv)  # `mpdelay`
    except Exception:
        log.exception("trigger: errore nei comandi di mpdelay")
    spec.pulse(srv)  # `spec_proc` di stanze e oggetti
    if not cfg.alive:
        return
    awake = _awake_zones(srv) if cfg.sleep_empty_zones else None
    for i, mob in enumerate(list(srv.mobs.values())):
        if i and i % YIELD_EVERY == 0:
            yield
        try:
            _live(mob, cfg, awake)
        except Exception:
            log.exception("mob vivi: errore per %r", getattr(mob, "name", mob))


def alive_tick(srv: Any) -> None:
    """Il giro dei mob che vivono (`mobile_activity`, parte non aggressiva). Un mob rotto viene loggato e non ferma gli
    altri. `mobs.alive: false` lo salta del tutto."""
    for _ in alive_steps(srv):
        pass
