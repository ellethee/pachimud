"""Il negoziante (`shopping_buy`, `shopping_sell`, `shopping_value`, `shopping_list`)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from pachimud.character.equipment import barbarian_refuses
from pachimud.character.light import can_see_obj
from pachimud.character.saving import is_immortal
from pachimud.fight.combat import tables
from pachimud.shop.handlers import resolve_handler
from pachimud.shop.schema import ShopProto, span_minutes
from pachimud.common.helpers.numbers import is_uint
from pachimud.i18n.translator import Translator
from pachimud.command.registry import COMMANDS
from pachimud.zone.room.room import can_see

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object

MAX_BUNCH = 9
"""Quanti oggetti si comprano insieme con `buy 5*spada`."""


def shop_of(mob: Creature) -> ShopProto | None:
    """Il negozio del mob, o `None` se non e' un negoziante."""
    return getattr(mob, "shop", None)


def keeper_in_room(ch: Creature, *, in_shop_room: bool = True) -> Creature | None:
    """Il primo negoziante nella stanza di `ch`. Con `in_shop_room` conta solo se la stanza e' quella del negozio (`in_room`)."""
    for mob in ch.room.characters_present:
        shop = shop_of(mob)
        if shop is not None and mob is not ch and (not in_shop_room or shop.room is None or shop.room == ch.room.vnum):
            return mob
    return None


# --- prezzi -------------------------------------------------------------------------------------------------------------

def _reaction(ch: Creature, cost: int) -> int:
    """`(chr_apply[CHR].reaction * cost) / 100`, con la divisione intera del C (verso lo zero)."""
    return int(tables(ch).shop_reaction(ch.charisma) * cost / 100)


def buy_price(shop: ShopProto, ch: Creature, cost: int, num: int = 1) -> int:
    """Quanto paga `ch` per `num` pezzi da `cost`: il costo per `profit_buy`, meno lo sconto del Carisma."""
    return int(num * (cost * shop.profit_buy - _reaction(ch, cost)))


def sell_price(shop: ShopProto, ch: Creature, cost: int) -> int:
    """Quanto riceve `ch` per un pezzo da `cost`: il costo per `profit_sell`, piu' il bonus del Carisma."""
    return int(cost * shop.profit_sell + _reaction(ch, cost))


# --- testi --------------------------------------------------------------------------------------------------------------

def _lang(ch: Creature) -> str | None:
    return ch.player.language if ch.player else None


def text(keeper: Creature, ch: Creature, key: str, **params: object) -> str:
    """Il messaggio `key` del negoziante per `ch`: quello del negozio nella lingua di `ch` (poi quella di default), o quello di serie."""
    shop = shop_of(keeper)
    custom = shop.messages.get(key, {}) if shop else {}
    default = getattr(getattr(ch.srv, "cfg", None), "default_language", "en")
    params.setdefault("player", ch.name)
    if (template := custom.get(_lang(ch) or "") or custom.get(default) or next(iter(custom.values()), "")) != "":

        return Translator.fill(template, f"shop:{key}", _lang(ch), **params)
    return ch.t(f"commands.shop.defaults.{key}", **params)


def say(keeper: Creature, ch: Creature, key: str, **params: object) -> None:
    """Il negoziante dice `key` a tutta la stanza."""
    params.setdefault("player", ch.name)  # il cliente, non chi ascolta
    for other in ch.room.characters_present:
        other.message(other.t("commands.shop.keeper.says", keeper=keeper.name, message=text(keeper, other, key, **params)))


def tell(keeper: Creature, ch: Creature, key: str, **params: object) -> None:
    """Il negoziante dice `key` a `ch` soltanto."""
    ch.message(ch.t("commands.shop.keeper.tells", keeper=keeper.name, message=text(keeper, ch, key, **params)))


def react_no_money(keeper: Creature, ch: Creature) -> None:
    """`temper1`: come reagisce a chi non ha soldi (vomita addosso, sogghigna, o niente)."""
    shop = shop_of(keeper)
    if shop is None or shop.no_money_reaction == "none":
        return
    if shop.no_money_reaction == "grin":
        ch.room.echo("commands.shop.keeper.grin", keeper=keeper.name)
        return

    if (puke := COMMANDS.get("puke")) is not None:
        puke(keeper, ch.name)


# --- stato --------------------------------------------------------------------------------------------------------------

def ensure_stock(keeper: Creature) -> None:
    """Ogni oggetto `produces` ha un pezzo nell'inventario del negoziante (oltre a quelli messi dal reset del mob)."""
    shop = shop_of(keeper)
    objects = getattr(keeper.srv, "object_manager", None)
    if shop is None or objects is None:
        return
    have = {o.vnum for o in keeper.inventory}
    for vnum in shop.produces:
        if vnum not in have:
            try:
                keeper.inventory.append(objects.get_new_instance(vnum))
            except ValueError:
                continue


def closed_reason(shop: ShopProto, hour: int, minute: int = 0) -> str | None:
    """`not_yet` (prima dell'apertura), `break` (pausa), `closed` (chiuso per oggi); `None` se e' aperto. In piu'
    `inventory` se e' chiuso per inventario; con `hours` valgono le fasce `hh:mm-hh:mm` al posto di `open1`..`close2`."""
    if shop.inventory_closed:
        return "inventory"
    if shop.hours:
        now, spans = hour * 60 + minute, sorted(span_minutes(s) for s in shop.hours)
        if any(a <= now < b if a < b else now >= a or now < b for a, b in spans):
            return None
        return "not_yet" if now < spans[0][0] else "closed" if now >= spans[-1][1] else "break"
    if hour < shop.open1:
        return "not_yet"
    if hour > shop.close1:
        if hour < shop.open2:
            return "break"
        if hour > shop.close2:
            return "closed"
    return None


def _hour(ch: Creature) -> tuple[int, int]:
    """Ora e minuto di gioco adesso (il minuto dalla frazione di ora-mud trascorsa; 12:00 se il server non ha un orologio)."""
    clock = getattr(ch.srv, "game_time", None)
    if not clock:
        return 12, 0
    cfg = getattr(ch.srv, "cfg", None)
    secs = max(0, int(time.time()) - cfg.time_epoch) % cfg.secs_per_mud_hour if cfg else 0
    return clock().hours, secs * 60 // (cfg.secs_per_mud_hour if cfg else 1)


def is_ok(keeper: Creature, ch: Creature) -> bool:
    """`is_ok`: il negozio e' aperto e il negoziante vede `ch`; altrimenti lo dice e ritorna falso."""

    shop = shop_of(keeper)
    if shop is None:
        return False
    if (reason := closed_reason(shop, *_hour(ch))) is not None:
        say(keeper, ch, f"closed_{reason}")
        return False
    if not can_see(keeper, ch):
        say(keeper, ch, "cannot_see")
        return False
    return True


def trade_with(shop: ShopProto, item: Object) -> bool:
    """`trade_with`: il negoziante compra questo tipo di oggetto e l'oggetto ha un valore."""
    return item.cost >= 1 and item.proto.object_type in shop.trades


def producing(shop: ShopProto, item: Object) -> bool:
    """L'oggetto e' uno di quelli che il negozio produce."""
    return item.vnum in shop.produces


def find_item(items: list[Object], word: str, ch: Creature) -> Object | None:
    """Il primo oggetto visibile con una parola chiave che inizia per `word` (`2.spada` per il secondo)."""
    n, _, name = word.partition(".")
    index, name = (int(n), name) if is_uint(n) and name else (1, word)
    matches = [o for o in items if can_see_obj(ch, o) and any(k.startswith(name.lower()) for k in o.keywords.lower().split())]
    return matches[index - 1] if 0 < index <= len(matches) else None


def parse_bunch(word: str) -> tuple[int, str]:
    """`getabunch`: `5*spada` -> `(5, "spada")` (al massimo 9); senza numero `(1, word)`."""
    count, star, name = word.partition("*")
    if star and is_uint(count) and name and int(count) >= 1:
        return min(int(count), MAX_BUNCH), name
    return 1, word


# --- comandi ------------------------------------------------------------------------------------------------------------

def _handled(keeper: Creature, ch: Creature, action: str, words: list[str]) -> bool:
    """L'hook Python del negozio, se c'e': ritorna vero se ha gestito lui il comando."""
    shop = shop_of(keeper)
    handler = resolve_handler(shop.handler) if shop and shop.handler else None
    return bool(handler and handler(keeper, ch, action, words))


def shopping_list(keeper: Creature, ch: Creature, words: list[str]) -> None:
    """`list`: cosa si puo' comprare e a che prezzo."""
    shop = shop_of(keeper)
    if shop is None or _handled(keeper, ch, "list", words):
        return
    ensure_stock(keeper)
    if not is_ok(keeper, ch):
        return
    lines = [ch.t("commands.shop.list.header")]
    from pachimud.server.gmcp import italian  # in funzione: rompe un ciclo di import

    italian.emit(ch, "Shop.Objs", italian.shop_objs(keeper, ch))  # prima del testo: il client lo legge alla riga d'apertura
    liquids = getattr(ch.srv, "liquids", None) or {}
    found = False
    for item in keeper.inventory:
        if not can_see_obj(ch, item) or item.cost <= 0:
            continue
        found = True
        name = item.short_description
        if item.is_drinkcon and item.units and (liquid := liquids.get(item.liquid)) is not None:
            name = ch.t("commands.shop.list.of_liquid", item=name, liquid=liquid.name(_lang(ch)))
        line = ch.t("commands.shop.list.line", item=name, price=buy_price(shop, ch, item.cost))
        lines.append(line[:1].upper() + line[1:])
    if not found:
        lines.append(ch.t("commands.shop.list.nothing"))
    ch.tell(*lines)


def shopping_value(keeper: Creature, ch: Creature, words: list[str]) -> None:
    """`value`: quanto il negoziante pagherebbe un oggetto di `ch`."""
    shop = shop_of(keeper)
    if shop is None or _handled(keeper, ch, "value", words):
        return
    if not is_ok(keeper, ch):
        return
    if not words:
        tell(keeper, ch, "ask_value")
    elif (item := find_item(ch.inventory, words[0], ch)) is None:
        tell(keeper, ch, "no_such_item2")
    elif not trade_with(shop, item):
        tell(keeper, ch, "do_not_buy")
    else:
        tell(keeper, ch, "value", coins=sell_price(shop, ch, item.cost))


def shopping_buy(keeper: Creature, ch: Creature, words: list[str]) -> None:
    """`buy [N*]oggetto`: compra dal negoziante (gli oggetti prodotti sono sempre disponibili)."""
    shop = shop_of(keeper)
    if shop is None or _handled(keeper, ch, "buy", words):
        return
    ensure_stock(keeper)
    if not is_ok(keeper, ch):
        return
    if not words:
        tell(keeper, ch, "ask_buy")
        return
    num, name = parse_bunch(words[0])
    item = find_item(keeper.inventory, name, ch)
    if item is None:
        tell(keeper, ch, "no_such_item1")
        return
    if item.cost <= 0:
        tell(keeper, ch, "no_such_item1")
        keeper.inventory.remove(item)
        return
    total = buy_price(shop, ch, item.cost, num)
    unit = buy_price(shop, ch, item.cost)
    if ch.gold < total and not is_immortal(ch):
        tell(keeper, ch, "missing_cash2")
        react_no_money(keeper, ch)
        return
    if barbarian_refuses(ch, item):
        ch.message(ch.t("commands.shop.buy.errors.barbarian"))
        return
    if ch.carried_number + num > ch.max_carry_number:
        ch.message(ch.t("commands.shop.buy.errors.too_many", object=item.short_description))
        return
    if ch.carried_weight + num * item.weight > ch.max_carry_weight:
        ch.message(ch.t("commands.shop.buy.errors.too_heavy", object=item.short_description))
        return
    ch.room.echo("commands.shop.buy.room.bought", exclude=[ch], player=ch.name, object=item.short_description)
    tell(keeper, ch, "message_buy", coins=total)
    ch.message(ch.t("commands.shop.buy.player.have", object=item.short_description, num=num))
    delivered = 0
    for _ in range(num):
        if producing(shop, item):
            new = ch.srv.object_manager.get_new_instance(item.vnum)  # type: ignore[attr-defined]
        else:
            stock = [o for o in keeper.inventory if can_see_obj(ch, o) and any(k.startswith(name.lower()) for k in o.keywords.lower().split())]
            if not stock:
                ch.message(ch.t("commands.shop.buy.errors.sold_out"))
                break
            new = stock[0]
            keeper.inventory.remove(new)
        if not is_immortal(ch):
            ch.gold -= unit
        keeper.gold += unit
        ch.inventory.append(new)
        delivered += 1


def shopping_sell(keeper: Creature, ch: Creature, words: list[str]) -> None:
    """`sell oggetto`: vende un oggetto che `ch` porta al negoziante."""
    shop = shop_of(keeper)
    if shop is None or _handled(keeper, ch, "sell", words):
        return
    if not is_ok(keeper, ch):
        return
    if not words:
        tell(keeper, ch, "ask_sell")
        return
    item = find_item(ch.inventory, words[0], ch)
    if item is None:
        tell(keeper, ch, "no_such_item2")
        return
    if item.no_drop and not is_immortal(ch):
        ch.message(ch.t("commands.shop.sell.errors.no_drop", object=item.short_description))
        return
    if not trade_with(shop, item):
        tell(keeper, ch, "do_not_buy")
        return
    if keeper.gold < sell_price(shop, ch, item.cost):
        tell(keeper, ch, "missing_cash1")
        return
    cost = item.cost
    kind = item.proto.object_type
    if kind in ("WAND", "STAFF"):  # il valore cala con le cariche usate
        cost = int(cost * item.charges / item.proto.max_charges) if item.proto.max_charges else 0  # type: ignore[attr-defined]
    elif kind == "ARMOR":  # e con l'usura
        cost = int(cost * item.armor_class / item.proto.armor_class) if item.proto.armor_class else 0  # type: ignore[attr-defined]
    item.overrides["cost"] = cost
    ch.room.echo("commands.shop.sell.room.sold", exclude=[ch], player=ch.name, object=item.short_description)
    payout = max(0, sell_price(shop, ch, cost))
    tell(keeper, ch, "message_sell", coins=payout)
    ch.message(ch.t("commands.shop.sell.player.has", keeper=keeper.name, object=item.short_description))
    if keeper.gold < payout:
        tell(keeper, ch, "missing_cash1")
        return
    ch.gold += payout
    keeper.gold -= payout
    ch.inventory.remove(item)
    same = any(any(k.startswith(words[0].lower()) for k in o.keywords.lower().split()) for o in keeper.inventory)
    if not (same or kind == "TRASH"):  # l'ha gia' in vendita (o e' spazzatura): lo butta via
        keeper.inventory.append(item)
