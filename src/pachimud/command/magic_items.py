"""Oggetti magici: `quaff` (pozioni), `recite` (pergamene) e `use` (bastoni e bacchette).

shortcut: le pergamene che insegnano (`level` <= 0) non ci sono; un bastone colpisce tutti nella stanza con la magia
(manca la scelta del bersaglio magia per magia)."""

from __future__ import annotations

from random import randint

from pachimud.character.creature import Creature
from pachimud.character.equipment import unequip
from pachimud.character.classes.abilities import has_ability
from pachimud.character.saving import is_immortal
from pachimud.common.helpers.target import get_character_target
from pachimud.fight.combat import can_fight, check_peaceful, set_wait, violence_pulses
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.object.object import Object
from pachimud.skill.casting import _start_fight_after_cast
from pachimud.skill.effects import run_effects, run_object_effects
from pachimud.skill.schema.loader_skill import LoaderSkill

from pachimud.common.helpers.target import find_item

from .equipment import gain_condition
from .registry import command

GROUP = "actions"
GROUP_DESCRIPTION = "Azioni"
IMPOLITE = "commands.actions.use.errors.impolite"
"""`check_peaceful` di `use` e `recite` per le magie violente: "Impolite magic is banned here."."""


def _held_or_carried(ch: Creature, word: str) -> tuple[Object | None, bool]:
    """L'oggetto portato con quel nome o, in mancanza, quello tenuto in mano; e se e' quello tenuto."""
    if (item := find_item(ch.inventory, word)) is not None:
        return item, False
    held = ch.equipped.get(P.HOLD)
    if held is not None and any(k.startswith(word.lower()) for k in held.keywords.lower().split()):
        return held, True
    return None, False


def _no_magic(ch: Creature) -> bool:
    """In una stanza `NO_MAGIC` la magia si dissolve (non per gli immortali)."""
    if "NO_MAGIC" in {f.upper() for f in getattr(ch.room, "flags", ())} and not is_immortal(ch):
        ch.message(ch.t("commands.actions.use.errors.blocked"))
        return True
    return False


def _no_pk(ch: Creature, spell: LoaderSkill, victim: Creature) -> bool:
    """Come `cast`: una magia violenta non tocca chi non si puo' combattere (avvisa `fight.no_pk` e ritorna vero)."""
    if spell.violent and victim is not ch and not can_fight(ch, victim):
        ch.message(ch.t("fight.no_pk"))
        return True
    return False


def _spell(ch: Creature, spell_id: str) -> LoaderSkill | None:
    manager = getattr(ch.srv, "skill_manager", None)
    return manager.skills.get(spell_id) if manager else None


def _consume(ch: Creature, item: Object, held: bool) -> None:
    """L'oggetto si dissolve: si toglie dalla mano, se c'era, ed esce dal gioco."""
    if held:
        unequip(ch, P.HOLD)
    elif item in ch.inventory:
        ch.inventory.remove(item)


@command("quaff")
def quaff_cmd(character: Creature, *words: str) -> None:
    """Beve una pozione: le sue magie colpiscono chi la beve."""
    ch = character
    item, held = _held_or_carried(ch, words[0]) if words else (None, False)
    if item is None:
        ch.message(ch.t("commands.actions.quaff.errors.no_item"))
        return
    if not is_immortal(ch):
        if ch.hunger > 23:  # type: ignore[attr-defined]
            ch.message(ch.t("commands.actions.quaff.errors.full"))
            return
        gain_condition(ch, "hunger", 1)
    if item.proto.object_type != "POTION":
        ch.message(ch.t("commands.actions.quaff.errors.only_potions"))
        return
    ch.qrm(to_me="commands.actions.quaff.player.done", to_room="commands.actions.quaff.room.done", params={"object": item.short_description})
    if ch.fighting and randint(1, 20) > ch.dexterity - (0 if held else 4):  # nella foga la pozione sfugge di mano e si rompe
        ch.qrm(to_me="commands.actions.quaff.player.shatter", to_room="commands.actions.quaff.room.shatter", params={"object": item.short_description})
        _consume(ch, item, held)
        return
    for spell_id in item.proto.spells:  # type: ignore[attr-defined]
        if (spell := _spell(ch, spell_id)) is not None:
            run_effects(spell, ch, ch, item.proto.level)  # type: ignore[attr-defined]
    _consume(ch, item, held)
    set_wait(ch, violence_pulses(ch))


@command("recite")
def recite_cmd(character: Creature, *words: str) -> None:
    """Recita una pergamena (`recite <pergamena> [bersaglio]`): le sue magie colpiscono il bersaglio, o chi la recita."""
    ch = character
    scroll, held = _held_or_carried(ch, words[0]) if words else (None, False)
    if scroll is None:
        ch.message(ch.t("commands.actions.recite.errors.no_item"))
        return
    if scroll.proto.object_type != "SCROLL":
        ch.message(ch.t("commands.actions.recite.errors.only_scrolls"))
        return
    victim: Creature | None = ch
    obj: Object | None = None
    if len(words) > 1:
        victim = get_character_target(ch, words[1])
        if victim is None:
            obj = find_item([*ch.inventory, *ch.room.objects_present, *ch.equipped.values()], words[1])
            if obj is None:
                ch.message(ch.t("commands.actions.recite.errors.nothing"))
                return
    if not is_immortal(ch) and not has_ability(ch, "scrolls"):  # senza la capacita' (mago, chierico, stregone) serve `read magic`
        learned = getattr(ch, "skill_percentages", {}).get("read_magic", 0)
        if learned == 0 or randint(1, 95) > learned:
            set_wait(ch, violence_pulses(ch) * 3)
            ch.message(ch.t("commands.actions.recite.errors.cant_read"))
            return
    ch.qrm(to_me="commands.actions.recite.player.done", to_room="commands.actions.recite.room.done", params={"object": scroll.short_description})
    for spell_id in scroll.proto.spells:  # type: ignore[attr-defined]
        spell = _spell(ch, spell_id)
        if spell is None or (spell.violent and check_peaceful(ch, IMPOLITE)) or (victim is not None and _no_pk(ch, spell, victim)) or _no_magic(ch):
            continue
        level = scroll.proto.level  # type: ignore[attr-defined]
        if obj is not None:
            run_object_effects(spell, ch, obj, level)
        elif victim is not None:
            run_effects(spell, ch, victim, level)
            _start_fight_after_cast(ch, spell, victim)
    _consume(ch, scroll, held)


@command("use")
def use_cmd(character: Creature, *words: str) -> None:
    """Usa un bastone (colpisce tutti qui) o una bacchetta (`use <bacchetta> <bersaglio>`) che tieni in mano."""
    ch = character
    stick = ch.equipped.get(P.HOLD)
    if not words or stick is None or not any(k.startswith(words[0].lower()) for k in stick.keywords.lower().split()):
        ch.message(ch.t("commands.actions.use.errors.not_held"))
        return
    if ch.ridden_by is not None:
        return
    kind = stick.proto.object_type
    if kind == "STAFF":
        _use_staff(ch, stick)
    elif kind == "WAND":
        _use_wand(ch, stick, words[1] if len(words) > 1 else "")
    else:
        ch.message(ch.t("commands.actions.use.errors.only_sticks"))


def _use_staff(ch: Creature, stick: Object) -> None:
    ch.qrm(to_me="commands.actions.use.player.tap", to_room="commands.actions.use.room.tap", params={"object": stick.short_description})
    spell = _spell(ch, stick.proto.spell or "")  # type: ignore[attr-defined]
    # il bastone non controlla la stanza PEACEFUL (a differenza della bacchetta): consuma la carica e lascia fare a `damage`
    charges = stick.state.get("charges", stick.proto.charges)  # type: ignore[attr-defined]
    if charges <= 0:
        ch.message(ch.t("commands.actions.use.errors.staff_powerless"))
        return
    stick.state["charges"] = charges - 1
    if _no_magic(ch) or spell is None:
        return
    for victim in list(ch.room.characters_present):
        if not spell.violent or (victim is not ch and can_fight(ch, victim)):
            run_effects(spell, ch, victim, stick.proto.level)  # type: ignore[attr-defined]
            _start_fight_after_cast(ch, spell, victim)
    set_wait(ch, violence_pulses(ch))


def _use_wand(ch: Creature, stick: Object, word: str) -> None:
    victim = get_character_target(ch, word) if word else None
    obj = None if victim else find_item([*ch.inventory, *ch.room.objects_present, *ch.equipped.values()], word) if word else None
    if victim is None and obj is None:
        ch.message(ch.t("commands.actions.use.errors.point_what"))
        return
    what = victim.name if victim else obj.short_description  # type: ignore[union-attr]
    ch.qrm(to_me="commands.actions.use.player.point", to_room="commands.actions.use.room.point",
           params={"object": stick.short_description, "target": what})
    spell = _spell(ch, stick.proto.spell or "")  # type: ignore[attr-defined]
    if spell is not None and (spell.violent and check_peaceful(ch, IMPOLITE) or victim is not None and _no_pk(ch, spell, victim)):
        return
    charges = stick.state.get("charges", stick.proto.charges)  # type: ignore[attr-defined]
    if charges <= 0:
        ch.message(ch.t("commands.actions.use.errors.wand_powerless"))
        return
    stick.state["charges"] = charges - 1
    if _no_magic(ch) or spell is None:
        return
    if victim is not None:
        run_effects(spell, ch, victim, stick.proto.level)  # type: ignore[attr-defined]
        _start_fight_after_cast(ch, spell, victim)
    elif obj is not None:
        run_object_effects(spell, ch, obj, stick.proto.level)  # type: ignore[attr-defined]
    set_wait(ch, violence_pulses(ch))
