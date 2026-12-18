"""Danno all'equipaggiamento: fuoco, gelo, energia, acido e colpi fisici
rovinano o distruggono gli oggetti indossati e trasportati.

shortcut: il tiro dei colpi fisici sceglie uno slot a caso tra tutti (collo e mano compresi); i resti
(`_make_scrap`) si raccolgono e si salvano come ogni oggetto; del tiro salvezza degli oggetti manca solo la parte che legge fuori
dall'array degli affect (la usa per bonus mai definiti)."""

import random
from collections.abc import Iterable
from typing import TYPE_CHECKING

from pachimud.character.equipment import unequip
from pachimud.config.balance import balance
from pachimud.object.enums import ObjectWearPosition
from pachimud.object.object import PORTAL_VNUM, SCRAP_VNUM, Object, make_scrap_pile

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.zone.room.room import Room

FIRE, COLD, BLOW, ACID = 1, 2, 4, 5  # 3 e' ELEC: nessuna trappola lo usa
"""`FIRE`..`ACID`: il tipo di danno agli oggetti (indice 1-5 nelle tabelle)."""
_ELEMENT = {"fire": FIRE, "cold": COLD, "energy": BLOW, "acid": ACID}
"""Danni elementali delle trappole -> tipo di danno agli oggetti."""
_BLOW_THRESHOLD = {"blunt": 10, "slash": 30}
"""Soglia di danno sopra cui un colpo fisico puo' rovinare un oggetto indossato.

`pierce` non c'e' di proposito: il perforante non rovina mai l'equipaggiamento (lo fissa `test_traps.py`).
"""
_MAX_ARMOR_WEAR = 75


def damage_stuff(victim: "Creature", kind: str, amount: int) -> None:
    """Se il danno `kind` (nome di `TrapDamage`) e' abbastanza forte, rovina l'equipaggiamento di `victim`."""
    if kind in _ELEMENT:
        if amount >= random.randint(1, 50):
            _damage_all(victim, _ELEMENT[kind])
    elif amount > _BLOW_THRESHOLD.get(kind, amount):
        if item := victim.equipped.get(random.choice(list(ObjectWearPosition))):  # slot a caso: spesso vuoto
            _damage_one(victim, item, BLOW)


def item_save(obj: Object, dam_type: int) -> bool:
    """L'oggetto resiste al danno `dam_type`? Fragili mai, immuni sempre, resistenti una volta su due
    in piu'; poi un d20 con gli affect di tiro salvezza dell'oggetto contro `balance.item_saves`."""
    flags = {f.upper() for f in obj.extra_flags}
    if "BRITTLE" in flags:
        return False
    if "IMMUNE" in flags or ("RESISTANT" in flags and random.randint(1, 100) >= 50):
        return True
    num = random.randint(1, 20)
    if num <= 1 or num >= 20:
        return num >= 20
    for key in ("SAVING_SPELL", "SAVE_ALL"):
        num -= obj.affects.get(key, 0) + obj.affects.get(f"APPLY_{key}", 0)
    if obj.proto.object_type != "ARMOR":
        num += 1
    if num <= 1 or num >= 20:
        return num >= 20
    return num >= balance.item_save(obj.proto.object_type).against(dam_type)


def _wear(obj: Object, dam_type: int) -> int:
    """Quanti punti perde l'oggetto (armi e armature: tanti quanti tiri falliti di fila, al piu'
    `_MAX_ARMOR_WEAR`), -1 se un altro oggetto va distrutto, 0 se non succede nulla."""
    if obj.proto.object_type in ("ARMOR", "WEAPON"):
        num = 0
        while not item_save(obj, dam_type):
            num += 1
            if num > _MAX_ARMOR_WEAR:
                break
        return num
    return 0 if obj.vnum == SCRAP_VNUM or item_save(obj, dam_type) else -1  # i resti non si distruggono


def _damage_one(victim: "Creature", obj: Object, dam_type: int) -> bool:
    """Tira il danno su `obj`, avvisa e, se si distrugge, lo sostituisce con i suoi resti."""
    num = _wear(obj, dam_type)
    if num == 0:
        return False
    victim.message(victim.t("trap.item_damaged", item=obj.short_description, kind=victim.t(f"trap.item_kind.{dam_type}")))
    if num > 0:
        if obj.proto.object_type == "ARMOR":
            obj.overrides["armor_class"] = obj.armor_class - num  # armatura: distrutta sotto lo 0
            if obj.overrides["armor_class"] > -1:
                return False
        else:
            obj.state["wear"] = obj.state.get("wear", 0) + num  # arma: il dado perde `wear` facce, distrutta a 0 (si ripara dal fabbro)
            if obj.weapon_dice[1] > 0:
                return False
    _make_scrap(victim, obj)
    return True


def _damage_all(victim: "Creature", dam_type: int) -> None:
    """Rovina ogni oggetto indossato e trasportato."""
    for item in [*victim.equipped.values(), *victim.inventory]:
        _damage_one(victim, item, dam_type)


def _make_scrap(victim: "Creature", obj: Object) -> None:
    """`obj` cade in pezzi; il suo contenuto e i resti finiscono nella stanza."""
    victim.qrm(to_me="trap.scrap_me", to_room="trap.scrap_room", params={"item": obj.short_description})
    if obj in victim.inventory:
        victim.inventory.remove(obj)
    else:
        for pos, worn in list(victim.equipped.items()):
            if worn is obj:
                unequip(victim, pos)
    room = victim.room
    scrap = make_scrap_pile(obj.short_description, SCRAP_TICKS)
    room.objects_present.append(scrap)
    room.objects_present.extend(obj.contents)
    obj.contents.clear()


SCRAP_TICKS = 20
"""Tick di vita dei resti (`value[0] = 20`)."""


def _rot(items: list[Object], spill: list[Object], room: "Room", carrier: "Creature | None" = None, *, floor: bool = False) -> None:
    """Un tick per gli oggetti di `items` e per cio' che contengono. A terra marcisce tutto cio' che ha un tempo (resti,
    portali, cadaveri); addosso o dentro un contenitore solo i cadaveri. Cio' che il cadavere
    conteneva finisce in `spill`: la stanza, anche se lo porta qualcuno, o il contenitore che lo teneva."""
    for obj in list(items):
        _rot(obj.contents, obj.contents, room)
        if "decay" not in obj.state or not (floor or obj.is_corpse):
            continue
        obj.state["decay"] -= 1
        if obj.state["decay"] > 0:
            continue
        if obj.vnum == PORTAL_VNUM or obj.proto.object_type == "PORTAL":
            room.echo("portal.vanishes", object=obj.short_description)
        elif carrier is not None:
            carrier.message(carrier.t("corpse.rots_carried", object=obj.short_description))
        items.remove(obj)
        spill.extend(obj.contents)
        obj.contents.clear()


def decay_scraps(room: "Room") -> None:
    """Un tick per cio' che e' nella stanza."""
    _rot(room.objects_present, room.objects_present, room, floor=True)


def decay_all(rooms: "Iterable[Room]", creatures: "Iterable[Creature]") -> None:
    """Un tick per tutte le stanze in memoria e per cio' che mob e giocatori portano: un cadavere raccolto, o posato
    altrove, marcisce come gli altri."""
    for room in list(rooms):
        if room.objects_present:
            decay_scraps(room)
    for creature in list(creatures):
        if creature.inventory or creature.equipped:
            room = creature.room
            _rot(creature.inventory, room.objects_present, room, creature)
            for worn in list(creature.equipped.values()):
                _rot(worn.contents, worn.contents, room)
