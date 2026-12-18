"""Trappole: scattano prendendo un oggetto, dal contenitore che le contiene o passando.

shortcut: avvelenarsi di nuovo con il veleno in corso allunga la durata (al massimo) ma non toglie altra forza."""

import random
from typing import TYPE_CHECKING

from pachimud.config.balance import balance
from pachimud.object.schema.loader_object import TrapProto
from pachimud.character.character import Character
from pachimud.character.race.enums import ResistanceFlags
from pachimud.character.equipment import mods_mask
from pachimud.fight.immunity import pre_proc_dam
from pachimud.character.saving import is_immortal, is_immortal_mob, no_hassle, saves_spell
from pachimud.object.damage import damage_stuff
from pachimud.object.object import Object
from random import randint
from pachimud.fight.combat import set_wait, violence_pulses

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

_PHYSICAL = {
    "fire": ResistanceFlags.FIRE,
    "cold": ResistanceFlags.COLD,
    "acid": ResistanceFlags.ACID,
    "energy": ResistanceFlags.ENERGY,
    "blunt": ResistanceFlags.BASH,
    "pierce": ResistanceFlags.PIERCE,
    "slash": ResistanceFlags.SLASH,
}
_DIRECTIONS = {"north": "NORTH", "east": "EAST", "south": "SOUTH", "west": "WEST", "up": "UP", "down": "DOWN"}
_NO_TELEPORT = ("PRIVATE", "TUNNEL", "NO_SUMMON", "NO_MAGIC")


def _armed(trap: Object) -> bool:
    return trap.is_trap and trap.charges > 0


def check_get(character: "Creature", item: Object, any_trigger: bool = False) -> bool:
    """Se `item` e' una trappola carica e scatta prenderla (con `any_trigger`,
    come `get all` in una stanza, scatta qualunque trappola carica), la fa scattare. Ritorna `True` se e' scattata."""
    if not no_hassle(character) and _armed(item) and (any_trigger or "OBJECT" in item.proto_as(TrapProto).triggers):
        trigger(character, item)
        return True
    return False


def check_inside(character: "Creature", box: Object) -> bool:
    """La prima trappola `OBJECT` carica dentro `box` scatta. Ritorna `True` se e' scattata."""
    return not no_hassle(character) and any(check_get(character, t) for t in box.contents)


def check_move(character: "Creature", direction: str) -> bool:
    """Una trappola `MOVE` della stanza, attiva in questa direzione, scatta (su chi cavalchi, se
    si e' in sella). Ritorna `True` se e' scattata: il movimento non avviene."""
    victim = character.mounted_on or character
    if no_hassle(character):
        return False
    flag = _DIRECTIONS.get(direction.lower())
    for obj in list(character.room.objects_present):
        if _armed(obj) and "MOVE" in obj.proto_as(TrapProto).triggers and flag in obj.proto_as(TrapProto).triggers:
            trigger(victim, obj)
            return True
    return False


def trigger(character: "Creature", trap: Object) -> None:
    """Avvisa, toglie una carica e applica l'effetto a `character` o, con `ROOM`, a tutti i presenti."""
    character.qrm(to_me="trap.noise", to_room="trap.noise")
    trap.state["charges"] = trap.charges - 1
    victims = list(character.room.characters_present) if "ROOM" in trap.proto_as(TrapProto).triggers else [character]
    for victim in victims:
        _apply(victim, trap)


def _damage(victim: "Creature", kind: str, amount: int) -> int:
    """`TrapDamage` fino ai danni veri: immortali, santuario, vulnerabilita'/resistenza/immunita' della razza, tiro
    salvezza contro la pietrificazione (`SAVING_PETRI`) che dimezza. Mai negativo."""
    if is_immortal(victim):
        return 0
    if victim.is_affected("SANCTUARY"):
        amount = max(amount // 2, 0)
    amount = max(pre_proc_dam(victim, kind, amount), 0)  # razza ed effetti attivi 
    if saves_spell(victim, "petri"):
        amount = max(amount // 2, 0)
    return max(amount, 0)


def _apply(victim: "Creature", trap: Object) -> None:
    """L'effetto della trappola su `victim`."""
    proto = trap.proto_as(TrapProto)
    kind, level = proto.damage, proto.level
    if kind in _PHYSICAL:
        if is_immortal_mob(victim):  # nessun effetto, nemmeno il messaggio
            return
        amount = _damage(victim, kind, 3 * level)
        damage_stuff(victim, kind, amount)
        key = "hit" if amount > 0 else "near"
        victim.qrm(to_me=f"trap.{key}_me.{kind}", to_room=f"trap.{key}_room.{kind}", params={"trap": trap.short_description})
        if amount > 0:
            victim.take_damage(amount)
    elif kind == "sleep":
        if victim.is_awake:
            victim.qrm(to_me="trap.sleep_me", to_room="trap.sleep_room")
            victim.is_sleeping = True
        victim.affects["SLEEP"] = balance.objects.trap_sleep_ticks
    elif kind == "poison":
        victim.qrm(to_me="trap.poison_me", to_room="trap.poison_room")
        race = victim.race_def
        if ResistanceFlags.POISON in (race.immunity if race else ResistanceFlags(0)) | mods_mask(victim, "immune"):
            victim.message(victim.t("trap.poison_immune"))
        else:
            apply_poison(victim, level * 2)
            victim.message(victim.t("trap.poison_felt"))
    elif kind == "teleport":
        _teleport(victim)


def _teleport(victim: "Creature") -> None:
    """Se non si salva, in una stanza a caso del mondo, escluse quelle private, tunnel, senza
    evocazioni o senza magia; in una stanza `DEATH` un mortale muore."""
    if saves_spell(victim, "spell"):
        victim.message(victim.t("trap.teleport_saved"))
        return
    rooms = [
        r
        for r in (victim.srv.rooms.values() if victim.srv else [])
        if not r.is_void and not any(f.upper() in _NO_TELEPORT for f in r.flags)
    ]
    if not rooms:
        victim.message(victim.t("trap.teleport_fail"))
        return
    victim.room.echo("trap.fade_out", exclude=[victim], player=victim.name, player_gender=victim.gender)
    destination = random.choice(rooms)
    victim.move_to_room(destination.vnum)
    victim.room.echo("trap.fade_in", exclude=[victim], player=victim.name, player_gender=victim.gender)


def apply_poison(victim: "Creature", ticks: int) -> None:
    """Ogni puntura somma la durata, `ticks`, e toglie altri `balance.character.poison_strength` di
    forza, restituita tutta alla fine del veleno (in `regen`). Giocatori: `poison_ticks`, che fa anche danno; mob:
    l'effetto `POISON`."""
    if isinstance(victim, Character):
        victim.poison_ticks += ticks
    else:
        victim.affects["POISON"] = victim.affects.get("POISON", 0) + ticks
    victim.strength -= balance.character.poison_strength
    victim.poison_strength += balance.character.poison_strength


def cure_poison(victim: "Creature") -> bool:
    """Toglie il veleno e restituisce la forza che aveva tolto; ritorna se c'era del veleno."""
    poisoned = victim.affects.pop("POISON", None) is not None or getattr(victim, "poison_ticks", 0) > 0
    if isinstance(victim, Character):
        victim.poison_ticks = 0
    victim.strength += victim.poison_strength
    victim.poison_strength = 0
    return poisoned


def remove_trap(character: "Creature", trap: Object) -> bool:
    """Con la percentuale di `remove_trap` la trappola si disinnesca, altrimenti
    scatta su chi ci prova. Un contenitore vale per la prima trappola carica che ha dentro. Ritorna se e' stato un tentativo."""

    if trap.is_container:
        for inner in trap.contents:
            if _armed(inner):
                return remove_trap(character, inner)
    elif not trap.is_trap:
        character.message(character.t("skill:remove_trap.errors.not_trap"))
        return False
    if trap.charges <= 0:
        character.message(character.t("skill:remove_trap.errors.sprung"))
        return False
    learned = 100 if is_immortal(character) else getattr(character, "skill_percentages", {}).get("remove_trap", 0)
    params = {"object": trap.short_description}
    if randint(1, 101) < learned:
        character.qrm(to_me="skill:remove_trap.player.done", to_room="skill:remove_trap.room.done", params=params)
        trap.state["charges"] = 0
        from pachimud import objectives  # import tardivo: evita cicli

        objectives.add(character, "traps_disarmed")  # ARTIFICIERE
        set_wait(character, violence_pulses(character) * 3)
    else:
        character.qrm(to_me="skill:remove_trap.player.fail", to_room="skill:remove_trap.room.fail", params=params)
        trigger(character, trap)
    return True
