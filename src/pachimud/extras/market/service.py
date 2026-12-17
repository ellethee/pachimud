"""Operazioni del mercato sul personaggio (manuale 8.5): raccolta, produzione, donazione, trattenere, inserzioni e compravendita.

Ogni operazione ritorna `None` se e' riuscita o la chiave dell'errore (sotto `commands.market.errors`); i testi li dice il comando.
La bancarella sta nella colonna JSON `market` del personaggio, come gli oggetti dell'inventario (`Object.to_json`)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from pachimud.extras.market.balance import balance
from pachimud.character.character import MAX_COUNTER, Character
from pachimud.object.object import Object

from . import rules
from pachimud.server.instance import get_server
from pachimud import objectives

_USED = "traded"


def now() -> datetime:
    """L'istante corrente (UTC)."""
    return datetime.now(UTC)


def market_of(ch: Character) -> dict[str, Any]:
    """Lo stato di mercato del personaggio, completo."""
    return rules.state_of(ch.ext["market"].data)


def role(ch: Character, at: datetime | None = None) -> int:
    """Il ruolo di mercato di `ch` (0 sotto il livello 6); aggiorna anche la licenza di Mercante."""
    market = market_of(ch)
    r = rules.role_of(ch.level, market["points"])
    rules.refresh_licence(market, r, at or now())
    return r


def stall(ch: Character) -> list[Object]:
    """Gli oggetti della bancarella di `ch`."""
    return [obj for obj, _ in ch._objects_from_json(market_of(ch)["stall"])]


def put_stall(ch: Character, items: list[Object]) -> None:
    """Riscrive la bancarella di `ch` con `items`."""
    market_of(ch)["stall"] = [o.to_json() for o in items]


def make_object(ch: Character, vnum: int) -> Object | None:
    """Una nuova istanza del prototipo `vnum`, o `None` se non esiste."""

    manager = get_server().object_manager
    if (proto := manager.objects_protos.get(vnum)) is None:
        return None
    obj = Object.from_proto(proto)
    obj.instance_id = manager.get_next_instance_id()
    return obj


def access(ch: Character, full: bool = True, at: datetime | None = None) -> str | None:
    """Puo' usare il mercato? `level` se ha meno del livello 6; con `full` anche `suspended` se la licenza e' sospesa (solo
    raccolta, inserzioni, compravendita e donazioni restano consentite)."""
    at = at or now()
    r = role(ch, at)
    if r == 0:
        return "level"
    return "suspended" if full and rules.licence_suspended(market_of(ch), at) else None


def collect(ch: Character, item: Object, room_objects: list[Object]) -> str | None:
    """`mercato raccolgo`: la materia prima a terra va nella bancarella (punti mercato e prestigio)."""
    if (err := access(ch, full=False)) is not None:
        return err
    if rules.category(item) != rules.RAW:
        return "not_raw"
    items = stall(ch)
    if len(items) >= balance.stall_limit:
        return "full"
    room_objects.remove(item)
    items.append(item)
    put_stall(ch, items)
    market = market_of(ch)
    rules.gain(market, "collect", r.points if (r := rules.recipe(item.proto)) else 1)
    market["stats"]["collected"] += 1
    return None


def missing(ch: Character, proto_market: Any) -> dict[int, int]:
    """I componenti (vnum -> quantita') che mancano nella bancarella per la ricetta."""
    have: dict[int, int] = {}
    for obj in stall(ch):
        have[obj.vnum] = have.get(obj.vnum, 0) + 1
    return {v: n - have.get(v, 0) for v, n in proto_market.ingredients.items() if have.get(v, 0) < n}


def produce(ch: Character, product: Object, at: datetime | None = None) -> str | None:
    """`mercato produco`: consuma i componenti della ricetta e mette il prodotto in bancarella (il ruolo basta per quella ricetta).
    `no_recipe` se non si produce, `role` se il ruolo e' basso, `missing` se mancano componenti."""
    if (err := access(ch, at=at)) is not None:
        return err
    recipe = rules.recipe(product.proto)
    if recipe is None or not recipe.ingredients:
        return "no_recipe"
    if role(ch, at) < recipe.role:
        return "role"
    if missing(ch, recipe):
        return "missing"
    items = stall(ch)
    for vnum, qty in recipe.ingredients.items():
        for _ in range(qty):
            items.remove(next(o for o in items if o.vnum == vnum))
    items.append(product)
    put_stall(ch, items)
    market = market_of(ch)
    rules.gain(market, "produce", recipe.points)
    market["stats"]["produced"] += 1

    objectives.add(ch, "market_products")  # MASTRO ARTIGIANO
    return None


def donate(ch: Character, index: int) -> str | None:
    """`mercato dono`: l'oggetto `index` (da 0) della bancarella va alla Gilda, senza ritorno."""
    items = stall(ch)
    if not 0 <= index < len(items):
        return "no_item"
    del items[index]
    put_stall(ch, items)
    return None


def keep(ch: Character, index: int, at: datetime | None = None) -> str | None:
    """`mercato trattengo`: il Mercante porta un oggetto da mercante della bancarella nell'inventario, fino a 5 a licenza."""
    if (err := access(ch, at=at)) is not None:
        return err
    market = market_of(ch)
    if role(ch, at) < rules.MERCHANT:
        return "merchant_only"
    items = stall(ch)
    if not 0 <= index < len(items) or rules.category(items[index]) != rules.MERCHANT_GOOD:
        return "not_merchant_good"
    if market["kept"] >= balance.keep_limit:
        return "keep_limit"
    ch.inventory.append(items.pop(index))
    put_stall(ch, items)
    market["kept"] += 1
    return None


@dataclass
class Listing:
    """Un'inserzione: `sell` (vendo l'oggetto `vnum` della bancarella) o `buy` (cerco `vnum`) a `price` monete."""

    id: int
    owner: str
    kind: str
    vnum: int
    price: int
    used: bool
    role: int
    created: datetime = field(default_factory=now)


@dataclass
class Board:
    """Le inserzioni del server: si azzerano ogni `balance.board_hours` ore reali (8.5.5)."""

    listings: list[Listing] = field(default_factory=list)
    next_id: int = 1
    cycle: datetime = field(default_factory=now)

    def current(self, at: datetime | None = None) -> list[Listing]:
        """Le inserzioni di adesso (azzera la lista se il ciclo di 4 ore e' finito)."""
        at = at or now()
        if at >= self.cycle + timedelta(hours=balance.board_hours):
            self.listings.clear()
            self.cycle = at
        return self.listings


def board_of(srv: Any) -> Board:
    """La bacheca del server (`srv.market_board`), creata al primo uso."""
    if getattr(srv, "market_board", None) is None:
        srv.market_board = Board()
    return srv.market_board


def post(ch: Character, srv: Any, kind: str, vnum: int, price: int, at: datetime | None = None) -> str | None:
    """`mercato vendo`/`compro`: affigge un'inserzione. Si vende solo cio' che si ha in bancarella e un oggetto da mercante solo
    da Mercante; il prezzo e' positivo."""
    if (err := access(ch, full=False, at=at)) is not None:
        return err
    if price <= 0:
        return "price"
    board = board_of(srv)
    if kind == "sell":
        item = next((o for o in stall(ch) if o.vnum == vnum), None)
        if item is None:
            return "no_item"
        if rules.category(item) == rules.MERCHANT_GOOD and role(ch, at) < rules.MERCHANT:
            return "merchant_only"
        used = bool(item.state.get(_USED))
    else:
        used = False
    board.current(at).append(Listing(board.next_id, ch.name, kind, vnum, price, used, role(ch, at)))
    board.next_id += 1
    return None


def trade(seller: Character, buyer: Character, vnum: int, used: bool, price: int, at: datetime | None = None) -> str | None:
    """Compravendita fra due giocatori nella stessa stanza: l'oggetto passa dalla bancarella del venditore a quella del
    compratore (a un oggetto da mercante, dato dal Mercante, va invece nell'inventario). Punti mercato a entrambi solo se l'oggetto
    e' nuovo e non e' da mercante."""
    if seller is buyer:
        return "self"
    for who in (seller, buyer):
        if (err := access(who, full=False, at=at)) is not None:
            return err
    items = stall(seller)
    idx = next((i for i, o in enumerate(items) if o.vnum == vnum and bool(o.state.get(_USED)) == used), None)
    if idx is None:
        return "gone"
    item = items[idx]
    retail = rules.category(item) == rules.MERCHANT_GOOD
    if retail and role(seller, at) < rules.MERCHANT:
        return "merchant_only"
    if buyer.gold < price:
        return "no_gold"
    if seller.gold + price > MAX_COUNTER:  # la borsa ha il tetto a 32 bit: il di piu' sparirebbe in silenzio
        return "seller_full"
    bought = stall(buyer)
    if not retail and len(bought) >= balance.stall_limit:
        return "full"
    seller.link_for_save(buyer)  # oro e oggetto cambiano di mano: si salvano insieme (`Character.link_for_save`)
    items.pop(idx)
    put_stall(seller, items)
    buyer.gold -= price
    seller.gold += price
    if retail:  # esce dal sistema di mercato: nessun punto mercato
        buyer.inventory.append(item)
    else:
        if not item.state.get(_USED) and (r := rules.recipe(item.proto)):
            for who in (seller, buyer):
                market_of(who)["points"] += r.points
        item.state[_USED] = True
        bought.append(item)
        put_stall(buyer, bought)
    for who, stat in ((seller, "sold"), (buyer, "bought")):
        market = market_of(who)
        market["prestige"] += balance.prestige["trade"]
        market["traded"] += 1
        market["stats"][stat] += 1
        rules.refresh_licence(market, role(who, at), at or now())
    return None
