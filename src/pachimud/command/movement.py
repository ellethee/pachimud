from typing import TYPE_CHECKING
from logging import getLogger
from random import randint

from pachimud.character.creature import Creature
from pachimud.character.preferences import is_on
from pachimud.character.saving import is_immortal
from pachimud.character.riding import dismount, is_humanoid, is_rideable, mount_ego_check, ride_check
from pachimud.fight.combat import hit, set_wait, violence_pulses
from pachimud.common.helpers.target import get_exit_target, get_param
from pachimud.object.object import Object
from pachimud.object.trap import check_move
from pachimud.zone.room.enums import Direction, DoorFlag

from .args import Critter
from pachimud.character.enums import Position

from .registry import command
from pachimud.zone.room.enums import SectorType
from pachimud.object.enums import ObjectType
from pachimud.character.saving import max_level
from pachimud.transport.service import board as board_transport

if TYPE_CHECKING:
    from pachimud.zone.room.room import Room

log = getLogger(__name__)

GROUP = "movement"
GROUP_DESCRIPTION = "Movimento"
MOVEMENT_LOSS = (1, 2, 2, 3, 4, 6, 8, 10, 2, 20, 4, 1, 2, 2, 4, 2, 6, 3, 5, 2)
"""Costo di movimento per `SectorType` (dentro, citta', campo, foresta, colline, montagna, nuoto, acqua profonda, aria,
sommerso, deserto, albero, citta' buia); in coda i settori (nuvola, tundra, fortezza, acqua ghiacciata,
spiaggia, giungla, strada), costi scelti per analogia (nuvola come l'aria, giungla fra foresta e collina, strada come citta')."""
MOVE_COST = 1
"""Costo minimo di un passo (volo, barca, creature senza terreno)."""


def movement_cost(character: Creature, to_room: "Room") -> int:
    """Il movimento che serve: in volo 1 (+2 se si entra al chiuso), in barca nell'acqua profonda 1, altrimenti la media
    fra i costi del terreno di partenza e di arrivo."""

    mount = character.mounted_on
    who = mount or character
    if who.is_affected("FLYING"):
        return 1 + (2 if "INDOORS" in (f.upper() for f in to_room.flags) else 0)
    here, there = character.room.sector_type, to_room.sector_type
    if SectorType.WATER_NOSWIM in (here, there) and any(o.proto.object_type == "BOAT" for o in character.inventory):
        return 1
    return (MOVEMENT_LOSS[here] + MOVEMENT_LOSS[there]) // 2


def terrain_error(character: Creature, to_room: "Room") -> str | None:
    """Le regole di terreno: l'acqua profonda vuole una barca (o il volo, o le branchie), l'aria il volo,
    il fondale le branchie; chi e' in sella conta con la sua cavalcatura. Ritorna la chiave dell'errore, o `None`.
    shortcut: gli immortali non hanno limiti nemmeno sull'acqua senza `nohassle`, serve solo per costruire."""

    if is_immortal(character):
        return None
    here, there = character.room.sector_type, to_room.sector_type
    mount = character.mounted_on
    flies = character.is_affected("FLYING") or (mount is not None and mount.is_affected("FLYING"))
    gills = character.is_affected("WATER_BREATH") or (mount is not None and mount.is_affected("WATER_BREATH"))
    if SectorType.WATER_NOSWIM in (here, there) and not flies:
        if mount is not None:
            return None if gills else "mount_needs_fly_or_swim"
        if not gills and not any(o.proto.object_type == "BOAT" for o in character.inventory):
            return "need_boat"
    if SectorType.FLYING in (here, there) and not flies:
        return "need_fly"
    if SectorType.UNDERWATER in (here, there) and not gills:
        return "need_gills"
    return None


def zone_access_error(character: Creature, to_room: "Room") -> str | None:
    """Livello massimo della zona: chi entra a piedi in un'altra zona con un livello sopra il suo `max_level` e' respinto (non
    gli immortali ne' i mob). Ritorna la chiave dell'errore, o `None`."""

    zone = getattr(to_room, "zone", None)
    if character.is_mob or is_immortal(character) or zone is None or zone is getattr(character.room, "zone", None):
        return None
    return "zone_level" if max_level(character) > zone.max_level else None


def move(character: Creature, direction: str, move_cmd: str | None = None) -> None:
    """Muove il giocatore nella direzione data, se l'uscita esiste, e' aperta e porta da qualche parte."""
    if character.room.is_void:
        character.message(character.t("commands.movement.move.errors.no_room"))
        return
    if character.fighting:  # da un combattimento si fugge con `flee`
        character.message(character.t("commands.movement.move.errors.fighting"))
        return
    # per direzione e non per keyword: "north" non deve prendere un'uscita con keyword "northgate"
    # le diagonali non sono in `Direction`: esistono solo dove una stanza le dichiara (`extra_exits`, le celle della wild)
    name = direction.upper()
    move_to = character.room.exits.get(Direction[name]) if name in Direction.__members__ else character.room.extra_exits.get(direction.lower())
    if not move_to or not move_to.target_vnum:
        character.message(character.t("commands.movement.move.errors.no_exit"))
        return
    if move_to.door_flag != DoorFlag.NONE and not move_to.is_open:
        # con keyword "Il/La {porta} e' chiuso/a", "secret" non rivela la porta, senza keyword messaggio generico
        if move_to.keywords and not move_to.door_name:
            character.message(character.t("commands.movement.move.errors.no_exit"))
        elif move_to.door_name:
            key = "door_closed_male" if move_to.is_male else "door_closed_female"
            character.message(character.t(f"commands.movement.move.errors.{key}", door=move_to.door_name))
        else:
            character.message(character.t("commands.movement.move.errors.door_closed"))
        return
    if move_to.climb and not character.is_affected("FLYING"):  # `EX_CLIMB`: solo volando o con `climb`
        character.message(character.t("commands.movement.move.errors.climb_only"))
        return
    if (to_room := move_to.target_room) is not None and (why := zone_access_error(character, to_room) or terrain_error(character, to_room)):
        character.message(character.t(f"commands.movement.move.errors.{why}"))
        return
    if check_move(character, direction):  # una trappola scattata ferma il passo
        return
    cost = movement_cost(character, move_to.target_room) if move_to.target_room is not None else MOVE_COST
    if character.mounted_on is not None:  # in sella paga la cavalcatura
        if character.mounted_on.move_current < cost:
            character.message(character.t("commands.movement.move.errors.mount_exhausted"))
            return
        character.mounted_on.move_current -= cost
    elif character.move_max:  # 0 = nessuna riserva (mob, creature di prova)
        if character.move_current < cost:
            character.message(character.t("commands.movement.move.errors.too_tired"))
            return
        if not is_immortal(character):
            character.move_current -= 1 if character.is_mob else cost
    character.move_to_room(move_to.target_vnum, direction=(move_cmd or direction).lower())
    cloud_fall(character)


def cloud_fall(character: Creature) -> None:
    """Settore NUVOLA: chi non vola cade nella stanza sotto (uscita giu'), e si fa male (3d6 danni)."""

    room = character.room
    who = character.mounted_on or character
    if room.sector_type != SectorType.CLOUD or who.is_affected("FLYING") or is_immortal(character):
        return
    down = room.exits.get(Direction.DOWN)
    if down is None or down.target_room is None or down.target_vnum is None:
        return
    character.message(character.t("commands.movement.move.fall.you"))
    character.move_to_room(down.target_vnum)
    character.message(character.t("commands.movement.move.fall.landed"))
    character.take_damage(sum(randint(1, 6) for _ in range(3)))


@command("enter")
def enter(character: Creature, *words: str) -> None:
    """Fa entrare il giocatore in un portale magico nella stanza (`portal`), o in un'uscita indicata per direzione o keyword.
    usage: enter <portale|uscita>
    """
    if not words:
        character.message(character.t("commands.movement.enter.errors.no_target"))
    elif board(character, words[0]):  # una carrozza o un battello fermi alla fermata
        return
    elif (gate := _find_portal(character, words[0])) is not None:
        _enter_portal(character, gate)
    elif (exit_ := get_exit_target(character, words[0])) is None:
        character.message(character.t("commands.movement.enter.errors.not_found", name=words[0]))
    else:
        move(character, exit_.direction.name.lower())


def board(character: Creature, word: str) -> bool:
    """Sale su un mezzo pubblico fermo qui (`transport/service.py`); `False` se `word` non e' un mezzo."""

    return board_transport(character, word)


def _find_portal(character: Creature, word: str) -> Object | None:
    """Il portale (`portal_to` nello stato) della stanza che ha `word` tra le parole chiave."""
    return next((o for o in character.room.objects_present if "portal_to" in o.state
                 and any(k.startswith(word.lower()) for k in o.keywords.lower().split())), None)


def _enter_portal(character: Creature, gate: Object) -> None:
    """Chi entra va alla stanza del portale, se esiste e non e' una galleria piena."""
    target = character.srv.room(gate.state["portal_to"])  # type: ignore[union-attr]
    if target is None or target.is_void:
        character.message(character.t("portal.nowhere"))
        return
    params = {"object": gate.short_description}
    character.qrm(to_me="portal.enters.you", to_room="portal.enters.room", params=params)
    character.move_to_room(target.vnum)
    character.room.echo("portal.appears", exclude=[character], actor=character, player=character.name)


@command("exits")
def exits(character: Creature, *_: str) -> None:
    """Mostra le uscite disponibili nella stanza corrente."""
    if character.room.is_void:
        character.message(character.t("commands.movement.move.errors.no_room"))
        return
    character.write(character.room.show_exits(character) + "\r\n")
    character.player.send_room_info()


""" commands to do
enter, exits, follow, mount, ridre
dismount, stand, rest, sit, sleep
wake, unlock, lock, open, close
"""


def _charmed(character: Creature) -> bool:
    """Chi e' affascinato non lascia il suo padrone: lo dice e ritorna vero."""
    if character.following is None or not character.is_affected("CHARM"):
        return False
    character.message(character.t("commands.movement.follow.errors.charmed", target=character.following.name))
    return True


@command("follow")
def follow(character: Creature, target: Critter, *_: str) -> None:
    """Fa seguire il giocatore a un altro personaggio (non chi ha `imposto noseguimi si`)."""
    if _charmed(character):
        return
    if target is not character and is_on(target, "noseguimi"):
        character.message(character.t("commands.misc.set.refuses_follow", target=target.name))
        return
    character.follow(target)


@command("unfollow")
def unfollow(character: Creature, *_: str) -> None:
    """Fa smettere al giocatore di seguire un altro personaggio."""
    if not _charmed(character):
        character.unfollow()


@command("mount")
def mount(character: Creature, target: Critter, *_: str) -> None:
    """Sale in sella a un cavallo o a un drago: puo' ribellarsi, scansarsi o farti cadere, secondo la tua abilita' `ride`.
    usage: mount <creatura>
    """
    ch = character
    params = get_param(ch, target)
    pulses = violence_pulses(ch)
    if not is_humanoid(ch):
        ch.message(ch.t("commands.movement.mount.errors.cannot_ride"))
    elif not is_rideable(target):
        ch.message(ch.t("commands.movement.mount.errors.not_rideable", **params))
    elif target.position < Position.STANDING:
        ch.message(ch.t("commands.movement.mount.errors.not_standing"))
    elif getattr(target, "mount_owner", None) not in (None, ch.name):  # una cavalcatura personale e' solo del suo padrone
        ch.message(ch.t("commands.movement.mount.errors.not_yours", **params))
    elif getattr(target, "tied_by", None) not in (None, ch.name):  # legata da un altro: nessuno puo' montarla
        ch.message(ch.t("commands.movement.mount.errors.tied", **params))
    elif target.ridden_by:
        ch.message(ch.t("commands.movement.mount.errors.already_ridden", raider=target.ridden_by.name, **params))
    elif ch.mounted_on:
        ch.message(ch.t("commands.movement.mount.errors.already_mounted", current_mount=ch.mounted_on.name, **params))
    elif (check := mount_ego_check(ch, target)) > 5:  # la cavalcatura attacca
        ch.qrm(to_me="commands.movement.mount.player.snarl", to_room="commands.movement.mount.room.snarl", params=params)
        set_wait(ch, pulses)
        hit(target, ch)
    elif check > -1:  # si scansa
        ch.qrm(to_me="commands.movement.mount.player.dodge", to_room="commands.movement.mount.room.dodge", params=params)
        set_wait(ch, pulses)
        ch.position = Position.SITTING
    elif ride_check(ch, 50):
        if hasattr(target, "tied_by"):
            target.tied_by = None  # type: ignore[attr-defined]  # chi l'aveva legata la scioglie salendo
        ch.mounted_on = target
        target.ridden_by = ch
        ch.qrm(to_me="commands.movement.mount.player.start", to_target=(target, "commands.movement.mount.target.start"),
               to_room="commands.movement.mount.room.start", params=params)
        ch.position = Position.MOUNTED
        ch.affects.pop("SNEAK", None)
    else:
        ch.qrm(to_me="commands.movement.mount.player.fail", to_target=(target, "commands.movement.mount.target.fail"),
               to_room="commands.movement.mount.room.fail", params=params)
        ch.position = Position.SITTING
        set_wait(ch, pulses * 2)


@command("unmount")
def unmount(character: Creature, *_: str) -> None:
    """Fa scendere il giocatore dalla creatura che sta montando."""
    mount_ = character.mounted_on
    if mount_ is None:
        character.message(character.t("commands.movement.unmount.errors.not_mounted"))
        return
    dismount(character, mount_)
    character.qrm(
        to_me="commands.movement.unmount.player.stop",
        to_target=(mount_, "commands.movement.unmount.target.stop"),
        to_room="commands.movement.unmount.room.stop",
    )
