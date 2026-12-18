"""Taverne: `menu`, `meal` (consumo) e `treat` (offro) nelle stanze con il flag `TAVERN`.

Non e' un sistema di negozi a parte: il piatto del giorno e' uno dei cibi (`FOOD`) che `produces` del negoziante presente nella
stanza, scelto in base al giorno di gioco, e costa quanto lo venderebbe lui (`shop.buy_price`). La taverna serve sempre, h24
(niente orari di apertura del negozio)."""

from pachimud.config.balance import balance
from pachimud.object.object import Object
from pachimud.character.creature import Creature
from pachimud.common.helpers.target import get_character_target
from pachimud.shop import keeper as shop
from pachimud.zone.room.flag_helpers import room_has_flag

from .equipment import gain_condition
from .registry import command
from pachimud import objectives

GROUP = "tavern"
GROUP_DESCRIPTION = "Taverne"
P = f"commands.{GROUP}"
MEAL_WORDS = ("pasto", "meal")
DRINK_WORDS = ("bere", "drink")
"""Le parole di `offro`: cosa si offre (in italiano e in inglese)."""


def _dish(ch: Creature) -> tuple[Creature, Object, int] | None:
    """`(negoziante, piatto del giorno, prezzo)` della taverna in cui e' `ch`; `None` (dicendolo) se la stanza non e' una taverna
    o non c'e' un piatto."""
    if not room_has_flag(ch.room, "TAVERN"):
        ch.message(ch.t(f"{P}.errors.not_here"))
        return None
    keeper = shop.keeper_in_room(ch)
    if keeper is not None:
        shop.ensure_stock(keeper)
    proto = shop.shop_of(keeper) if keeper is not None else None
    dishes = [] if keeper is None or proto is None else [o for vnum in proto.produces for o in keeper.inventory
                                                          if o.vnum == vnum and o.proto.object_type == "FOOD" and o.cost >= 0]
    if keeper is None or proto is None or not dishes:
        ch.message(ch.t(f"{P}.errors.no_dish"))
        return None
    clock = getattr(ch.srv, "game_time", None)
    today = clock() if clock else None
    index = (getattr(today, "month", 0) * 35 + getattr(today, "day", 0)) % len(dishes)
    dish = dishes[index]
    return keeper, dish, max(0, shop.buy_price(proto, ch, dish.cost))


def _pay(ch: Creature, keeper: Creature, price: int) -> bool:
    """`ch` paga `price` al negoziante; senza abbastanza monete lo dice e ritorna falso."""
    if ch.gold < price:
        ch.message(ch.t(f"{P}.errors.no_money", price=price))
        return False
    ch.gold -= price
    keeper.gold += price
    return True


def _feed(who: Creature, *, meal: bool) -> None:
    """Il piatto del giorno sazia del tutto (fame e sete a zero, cioe' al massimo di sazieta'); da bere toglie solo la sete."""
    for attr in ("thirst", *(("hunger",) if meal else ())):
        gain_condition(who, attr, balance.character.max_condition)


@command("menu")
def menu(character: Creature, *_: str) -> None:
    """Mostra il piatto del giorno della taverna e il suo costo.
    usage: menu
    """
    if (found := _dish(character)) is not None:
        _keeper, dish, price = found
        character.tell(character.t(f"{P}.menu.dish", dish=dish.short_description, price=price))


@command("meal")
def meal(character: Creature, *_: str) -> None:
    """Ordina e consuma il piatto del giorno: azzera fame e sete (`consumo pasto`).
    usage: meal [pasto]
    """
    ch = character
    if (found := _dish(ch)) is None:
        return
    keeper, dish, price = found
    if _pay(ch, keeper, price):
        _feed(ch, meal=True)

        objectives.add(ch, "meals")  # GAMBERO ROSSO
        ch.qrm(to_me=f"{P}.meal.player", to_room=f"{P}.meal.room", params={"dish": dish.short_description, "price": price})


@command("treat")
def treat(character: Creature, *words: str) -> None:
    """Offre un pasto o da bere a un altro personaggio presente in taverna (`offro pasto|bere <nome>`).
    usage: treat <pasto|bere> <nome>
    """
    ch = character
    what = words[0].lower() if words else ""
    if what not in (*MEAL_WORDS, *DRINK_WORDS) or len(words) < 2:
        ch.message(ch.t(f"{P}.treat.usage"))
        return
    if (found := _dish(ch)) is None:
        return
    keeper, dish, price = found
    target = get_character_target(ch, words[1])
    if target is None or target is ch or target is keeper:
        ch.message(ch.t(f"{P}.treat.no_target"))
    elif _pay(ch, keeper, price):
        is_meal = what in MEAL_WORDS
        _feed(target, meal=is_meal)
        kind = "meal" if is_meal else "drink"
        ch.qrm(to_me=f"{P}.treat.{kind}.player", to_target=(target, f"{P}.treat.{kind}.target"), to_room=f"{P}.treat.{kind}.room",
               params={"dish": dish.short_description, "price": price})
