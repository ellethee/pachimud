"""Indossare, impugnare, tenere, togliere, mangiare e bere."""

import re
from random import randint

from pachimud.common.helpers.local_text import text_for
from pachimud.config.balance import balance
from pachimud.object.schema.loader_object import DrinkConProto
from pachimud.character import equipment as eq
from pachimud.character.creature import Creature
from pachimud.character.liquids import Liquid
from pachimud.character.look import object_marks
from pachimud.character.saving import is_immortal
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.object.object import Object
from pachimud.object.trap import apply_poison
from pachimud.skill.effects import run_effects

from .registry import command
from pachimud.common.helpers.numbers import is_uint
from pachimud.common.helpers.target import find_item

GROUP = "actions"
GROUP_DESCRIPTION = "Azioni"


def _lang(ch: Creature) -> str | None:
    return ch.player.language if ch.player else None


def condition(ch: Creature, attr: str) -> int:
    """Sazieta' (`hunger`), sete (`thirst`) o ubriachezza (`drunk`) di `ch`; `-1` se non le ha (un mob): nessun controllo le riguarda."""
    return getattr(ch, attr, -1)


def gain_condition(ch: Creature, attr: str, value: int) -> None:
    """`gain_condition`: sazieta', sete o ubriachezza cambiano di `value` e restano tra 0 e 24 (`-1` non cambia)."""
    current = getattr(ch, attr, -1)
    if current != -1:
        setattr(ch, attr, max(0, min(balance.character.max_condition, current + value)))


@command("wear")
def wear_cmd(character: Creature, *words: str) -> None:
    """Indossa un oggetto (`wear <oggetto> [dove]`) o tutto (`wear all`): lo slot si sceglie dai flag dell'oggetto."""
    ch = character
    if not words:
        ch.message(ch.t("commands.actions.wear.errors.what"))
    elif words[0].lower() == "all":
        for item in list(ch.inventory):
            if flag := eq.choose_flag(item, allow_wield=True):
                eq.wear(ch, item, flag, silent_all=True)
    elif (item := find_item(ch.inventory, words[0])) is None:
        ch.message(ch.t("commands.actions.wear.errors.not_found", name=words[0]))
    elif len(words) > 1:
        flag = next((f for k, f in eq.KEYWORDS.items() if k.startswith(words[1].lower())), None)
        if flag is None:
            ch.message(ch.t("commands.actions.wear.errors.no_place", name=words[1]))
        else:
            eq.wear(ch, item, flag)
    elif (flag := eq.choose_flag(item, allow_wield=False)) is None:
        ch.message(ch.t("commands.actions.wear.errors.cannot", object=item.short_description))
    else:
        eq.wear(ch, item, flag)


@command("wield")
def wield_cmd(character: Creature, *words: str) -> None:
    """Impugna un'arma."""
    ch = character
    if not words:
        ch.message(ch.t("commands.actions.wield.errors.what"))
    elif (item := find_item(ch.inventory, words[0])) is None:
        ch.message(ch.t("commands.actions.wear.errors.not_found", name=words[0]))
    else:
        eq.wear(ch, item, "WIELD")


@command("hold")
def hold_cmd(character: Creature, *words: str) -> None:
    """Tiene un oggetto in mano (una luce va nello slot della luce)."""
    ch = character
    if not words:
        ch.message(ch.t("commands.actions.hold.errors.what"))
    elif (item := find_item(ch.inventory, words[0])) is None:
        ch.message(ch.t("commands.actions.wear.errors.not_found", name=words[0]))
    else:
        eq.wear(ch, item, "LIGHT" if item.proto.object_type == "LIGHT" else "HOLD")


def _worn(ch: Creature) -> list[tuple[P, Object]]:
    """Gli oggetti indossati nell'ordine di `equipment` (la numerazione di `remove <n>`)."""
    return [(pos, ch.equipped[pos]) for pos in eq.SHOW_ORDER if pos in ch.equipped]


def _cursed(ch: Creature, item: Object) -> bool:
    """Un mortale non si toglie un oggetto maledetto e glielo si dice. Vale per `remove <nome>` e anche per
    `remove <numero>` e `remove all`."""
    if item.no_drop and not is_immortal(ch):
        ch.message(ch.t("commands.actions.remove.errors.cursed"))
        return True
    return False


@command("remove")
def remove_cmd(character: Creature, *words: str) -> None:
    """Toglie un oggetto (`remove <nome>`, `remove <numero>` come in `equipment`, o `remove all`)."""
    ch = character
    if not words:
        ch.message(ch.t("commands.actions.remove.errors.what"))
    elif words[0].lower() == "all":
        removed = False
        for pos, item in _worn(ch):
            if _cursed(ch, item):
                continue
            if not eq.remove(ch, pos, quiet_room=True, fire_event=False):  # non fa scattare il trigger
                break
            removed = True
        if removed:
            ch.room.echo("commands.actions.remove.room.all", exclude=[ch], actor=ch, player=ch.name)
    elif is_uint(words[0][:1]):  # un numero o una lista `1,3,5`, tutti riferiti all'elenco di `equipment` di prima
        worn = _worn(ch)
        for token in words[0].split(","):
            if not is_uint(token[:1]):  # la lista finisce alla prima voce che non comincia con una cifra
                break
            number = int(re.match(r"[0-9]+", token)[0])  # type: ignore[index]  # `atoi`
            if 1 <= number <= len(worn):
                if not _cursed(ch, worn[number - 1][1]):
                    eq.remove(ch, worn[number - 1][0])
            else:
                ch.message(ch.t("commands.actions.remove.errors.no_number", number=token))
    else:
        found = next(
            (
                (p, o)
                for p, o in _worn(ch)
                if any(k.startswith(words[0].lower()) for k in o.keywords.lower().split())
            ),
            None,
        )
        if found is None:
            ch.message(ch.t("commands.actions.remove.errors.none"))
        elif not _cursed(ch, found[1]):
            eq.remove(ch, found[0])


def show_equipment(viewer: Creature, target: Creature, numbered: bool) -> None:
    """L'elenco di cio' che `target` usa: numerato per `equipment`, senza numeri per chi guarda un altro."""
    worn = _worn(target)
    lines = []
    if numbered:
        lines.append(viewer.t("commands.actions.equipment.player.header"))
        if not worn:
            lines.append(viewer.t("commands.actions.equipment.player.nothing"))
    elif worn:
        lines.append(viewer.t("commands.actions.equipment.other.header", name=target.name))
    for n, (pos, item) in enumerate(worn, 1):
        where = viewer.t(f"commands.actions.equipment.where.{pos.name.lower()}")
        lines.append(
            (f"[{n:2d}] " if numbered else "")
            + f"{where:<24} {text_for(viewer, item.short_description)}{object_marks(viewer, item)}"
        )
    viewer.tell(*lines)


@command("equipment")
def equipment_cmd(character: Creature, *_: str) -> None:
    """Mostra cio' che stai usando."""
    show_equipment(character, character, numbered=True)


@command("eat")
def eat_cmd(character: Creature, *words: str) -> None:
    """Mangia un cibo (`FOOD`): aumenta la sazieta' di tante ore quante ne ha; un cibo avvelenato avvelena."""
    ch = character
    item = find_item(ch.inventory, words[0]) if words else None
    if item is None:
        ch.message(ch.t("commands.actions.eat.errors.not_found"))
    elif item.proto.object_type != "FOOD" and not is_immortal(ch):
        ch.message(ch.t("commands.actions.eat.errors.refuses"))
    elif condition(ch, "hunger") > balance.character.satiated:
        ch.message(ch.t("commands.actions.eat.errors.too_full"))
    else:
        ch.qrm(
            to_me="commands.actions.eat.player.done",
            to_room="commands.actions.eat.room.done",
            params={"object": item.short_description},
        )
        hours = item.state.get("hours", getattr(item.proto, "hours", 0))
        gain_condition(ch, "hunger", hours)
        if condition(ch, "hunger") > balance.character.satiated:
            ch.message(ch.t("commands.actions.eat.player.full"))
        if item.is_poisoned and not is_immortal(ch):
            ch.qrm(to_me="commands.actions.eat.player.strange", to_room="commands.actions.eat.room.strange")
            apply_poison(ch, hours * 2)
        ch.inventory.remove(item)
        manager = getattr(ch.srv, "skill_manager", None)
        for key in item.affects:  # la magia colpisce chi mangia, a livello 6
            if (
                key.startswith("EAT_SPELL:")
                and manager
                and (spell := manager.skills.get(key.split(":", 1)[1]))
            ):
                run_effects(spell, ch, ch, 6)


@command("drink")
def drink_cmd(character: Creature, *words: str) -> None:
    """Beve da un recipiente (`DRINKCON`) che hai con te o da una fontana nella stanza."""
    ch = character
    item = (
        (
            find_item(ch.inventory, words[0])
            or find_item([o for o in ch.room.objects_present if o.proto.object_type == "FOUNTAIN"], words[0])
        )
        if words
        else None
    )
    if item is None:
        ch.message(ch.t("commands.actions.drink.errors.not_found"))
        return
    kind = item.proto.object_type
    if kind not in ("DRINKCON", "FOUNTAIN"):
        ch.message(ch.t("commands.actions.drink.errors.cannot"))
    elif condition(ch, "drunk") > balance.character.sloshed and condition(ch, "thirst") > 0:
        ch.qrm(to_me="commands.actions.drink.errors.sloshed", to_room="commands.actions.drink.room.sloshed")
    elif condition(ch, "hunger") > balance.character.satiated and condition(ch, "thirst") > 0:
        ch.message(ch.t("commands.actions.drink.errors.too_full"))
    elif kind == "DRINKCON" and item.units <= 0:
        ch.message(ch.t("commands.actions.drink.errors.empty", object=item.short_description))
    else:
        _drink(ch, item, kind == "FOUNTAIN")


def _drink(ch: Creature, item: Object, fountain: bool, sip: bool = False) -> None:
    """Una sorsata: quante unita' dipende dalla sete e dall'ubriachezza del liquido (`sip`: una sola); cambia
    ubriachezza, sazieta' e sete, e il recipiente pesa meno."""
    liquids = getattr(ch.srv, "liquids", None) or {}
    liquid = liquids.get("water" if fountain else item.liquid)
    if liquid is None:
        return
    amount = 1 if sip else (25 - max(0, condition(ch, "thirst"))) // liquid.drunk if liquid.drunk > 0 else randint(3, 10)
    if not fountain:
        amount = min(amount, item.units)
    _announce_drink(ch, item, liquid, "sip" if sip else "drink")
    for attr, per_unit in (("drunk", liquid.drunk), ("hunger", liquid.full), ("thirst", liquid.thirst)):
        gain_condition(ch, attr, int(per_unit * amount / 4))  # divisione intera del C: verso lo zero
    if condition(ch, "drunk") > balance.character.tipsy:
        ch.message(ch.t("commands.actions.drink.player.drunk"))
    if condition(ch, "thirst") > balance.character.satiated:
        ch.message(ch.t("commands.actions.drink.player.not_thirsty"))
    if condition(ch, "hunger") > balance.character.satiated:
        ch.message(ch.t("commands.actions.drink.player.full"))
    if not fountain:
        _drink_from_container(ch, item, amount, 3 if sip else amount * 3)


def _announce_drink(ch: Creature, item: Object, liquid: Liquid, verb: str) -> None:
    """Dice a chi beve e a chi e' nella stanza cosa si beve (`verb`: `drink` o `sip`), ciascuno nella sua lingua."""
    name = liquid.name(_lang(ch), getattr(getattr(ch.srv, "cfg", None), "default_language", "en"))
    ch.message(ch.t(f"commands.actions.{verb}.player.done", liquid=name))
    for other in ch.room.characters_present:
        if other is not ch:
            other.message(
                other.t(
                    f"commands.actions.{verb}.room.done",
                    player=ch.name,
                    object=item.short_description,
                    liquid=liquid.name(_lang(other), "en"),
                )
            )


def _drink_from_container(ch: Creature, item: Object, amount: int, poison: int) -> None:
    """Cio' che vale per un recipiente e non per una fontana: veleno (`poison`), unita' tolte, fiala vuota buttata."""
    if item.is_poisoned:
        ch.qrm(to_me="commands.actions.drink.player.strange", to_room="commands.actions.drink.room.strange")
        apply_poison(ch, poison)
    if not getattr(item.proto, "permanent", False):
        _remove_liquid(item, amount)
    if item.units <= 0 and item.proto_as(DrinkConProto).capacity < balance.objects.vial_capacity and item in ch.inventory:
        ch.inventory.remove(item)  # una piccola fiala si butta via quando e' vuota


def _remove_liquid(item: Object, amount: int) -> None:
    """Toglie `amount` unita' (e il loro peso); a recipiente vuoto torna acqua non avvelenata."""
    item.state["units"] = item.units - amount
    item.overrides["weight"] = max(
        0, item.weight - amount
    )  # il liquido pesa 1 per unita'
    if item.units <= 0:
        item.state.pop("liquid", None)
        item.state.pop("poisoned", None)


@command("sip")
def sip_cmd(character: Creature, *words: str) -> None:
    """Assaggia un sorso da un recipiente che porti: una sola unita'."""
    ch = character
    item = find_item(ch.inventory, words[0]) if words else None
    if item is None:
        ch.message(ch.t("commands.actions.drink.errors.not_found"))
    elif item.proto.object_type != "DRINKCON":
        ch.message(ch.t("commands.actions.sip.errors.cannot"))
    elif condition(ch, "drunk") > balance.character.tipsy:
        ch.qrm(to_me="commands.actions.sip.errors.drunk", to_room="commands.actions.sip.room.drunk")
    elif item.units <= 0:
        ch.message(ch.t("commands.actions.drink.errors.empty", object=item.short_description))
    else:
        _drink(ch, item, False, sip=True)


@command("taste")
def taste_cmd(character: Creature, *words: str) -> None:
    """Assaggia un cibo (un'ora di sazieta', un boccone in meno) o un recipiente (come `sip`)."""
    ch = character
    item = find_item(ch.inventory, words[0]) if words else None
    if item is None:
        ch.message(ch.t("commands.actions.drink.errors.not_found"))
    elif item.proto.object_type == "DRINKCON":
        sip_cmd(ch, *words)
    elif item.proto.object_type != "FOOD":
        ch.message(ch.t("commands.actions.taste.errors.cannot"))
    else:
        ch.qrm(
            to_me="commands.actions.taste.player.done",
            to_room="commands.actions.taste.room.done",
            params={"object": item.short_description},
        )
        gain_condition(ch, "hunger", 1)
        if condition(ch, "hunger") > balance.character.satiated:
            ch.message(ch.t("commands.actions.eat.player.full"))
        if item.is_poisoned and not is_immortal(ch):
            ch.message(ch.t("commands.actions.taste.player.bad"))
            apply_poison(ch, 2)
        item.state["hours"] = getattr(item, "state", {}).get("hours", getattr(item.proto, "hours", 0)) - 1
        if item.state["hours"] <= 0:
            ch.message(ch.t("commands.actions.taste.player.gone"))
            ch.inventory.remove(item)


@command("pour")
def pour_cmd(character: Creature, *words: str) -> None:
    """`pour <recipiente> out` lo svuota, `pour <recipiente> <altro>` versa il liquido nell'altro."""
    ch = character
    src = find_item(ch.inventory, words[0]) if words else None
    if not words:
        ch.message(ch.t("commands.actions.pour.errors.what"))
    elif src is None:
        ch.message(ch.t("commands.actions.drink.errors.not_found"))
    elif src.proto.object_type != "DRINKCON":
        ch.message(ch.t("commands.actions.pour.errors.cannot"))
    elif src.units <= 0:
        ch.message(ch.t("commands.actions.drink.errors.empty", object=src.short_description))
    elif len(words) < 2:
        ch.message(ch.t("commands.actions.pour.errors.where"))
    elif words[1].lower() == "out":
        ch.qrm(
            to_me="commands.actions.pour.player.out",
            to_room="commands.actions.pour.room.out",
            params={"object": src.short_description},
        )
        _remove_liquid(src, src.units)
    elif (dst := find_item(ch.inventory, words[1])) is None:
        ch.message(ch.t("commands.actions.drink.errors.not_found"))
    elif dst.proto.object_type != "DRINKCON":
        ch.message(ch.t("commands.actions.pour.errors.cannot_into"))
    elif dst is src:
        ch.message(ch.t("commands.actions.pour.errors.same"))
    elif dst.units > 0 and dst.liquid != src.liquid:
        ch.message(ch.t("commands.actions.pour.errors.other_liquid"))
    elif dst.units >= dst.proto.capacity:
        ch.message(ch.t("commands.actions.pour.errors.no_room"))
    else:
        _transfer(ch, src, dst, min(src.units, dst.proto.capacity - dst.units))


def _transfer(
    ch: Creature,
    src: Object,
    dst: Object,
    amount: int,
    liquid: str | None = None,
    poisoned: bool | None = None,
) -> None:
    """Versa `amount` unita' di `liquid` (di `src` se manca) in `dst`: peso, liquido e veleno seguono."""
    liquid = liquid or src.liquid
    poisoned = src.is_poisoned if poisoned is None else poisoned
    name = (getattr(ch.srv, "liquids", None) or {}).get(liquid)
    ch.message(
        ch.t(
            "commands.actions.pour.player.done",
            liquid=name.name(_lang(ch)) if name else liquid,
            object=dst.short_description,
        )
    )
    dst.state["liquid"] = liquid
    dst.state["units"] = dst.units + amount
    dst.overrides["weight"] = dst.weight + amount
    if poisoned:
        dst.state["poisoned"] = True
    if src is not dst and src.proto.object_type == "DRINKCON":
        _remove_liquid(src, amount)


@command("fill")
def fill_cmd(character: Creature, *words: str) -> None:
    """Riempie d'acqua un recipiente che porti, da una fontana nella stanza (estensione)."""
    ch = character
    dst = find_item(ch.inventory, words[0]) if words else None
    fountain = next((o for o in ch.room.objects_present if o.proto.object_type == "FOUNTAIN"), None)
    if not words:
        ch.message(ch.t("commands.actions.fill.errors.what"))
    elif dst is None:
        ch.message(ch.t("commands.actions.drink.errors.not_found"))
    elif dst.proto.object_type != "DRINKCON":
        ch.message(ch.t("commands.actions.pour.errors.cannot_into"))
    elif fountain is None:
        ch.message(ch.t("commands.actions.fill.errors.no_fountain"))
    elif dst.units > 0 and dst.liquid != "water":
        ch.message(ch.t("commands.actions.pour.errors.other_liquid"))
    elif dst.units >= dst.proto.capacity:
        ch.message(ch.t("commands.actions.pour.errors.no_room"))
    else:
        _transfer(ch, fountain, dst, dst.proto.capacity - dst.units, "water", False)
