"""Mercato: `market` (`mercato`) con le azioni `collect` (raccolgo), `produce` (produco),
`buy` (compro), `sell` (vendo), `accept` (accetto), `listings` (inserzioni), `donate` (dono), `keep` (trattengo), `stall`
(bancarella), `who` (chi), `stats` (statistiche) e `ranking` (classifica). Produzione, inserzioni e compravendite si fanno nelle stanze
con il flag `MARKET_STALLS`. Le ricette stanno nei dati degli oggetti (`market:`)."""

from __future__ import annotations

from typing import Any

from pachimud.extras.market.balance import balance
from pachimud.common.helpers.local_text import text_for
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.extras.market import rules, service
from pachimud.extras.market.models import MarketState
from pachimud.extras.market.schema import MarketProto
from pachimud.object.object import Object
from pachimud.zone.room.room import can_see

from pachimud.api import async_command
from pachimud.common.helpers.numbers import is_uint
from pachimud.character.models import PlayerCharacter
from sqlalchemy import select

GROUP = "market"
GROUP_DESCRIPTION = "Mercato"
P = f"commands.{GROUP}"
ACTIONS = {
    "collect": "collect", "raccolgo": "collect", "produce": "produce", "produco": "produce", "buy": "buy", "compro": "buy",
    "sell": "sell", "vendo": "sell", "accept": "accept", "accetto": "accept", "listings": "listings", "inserzioni": "listings",
    "donate": "donate", "dono": "donate", "keep": "keep", "trattengo": "keep", "stall": "stall", "bancarella": "stall",
    "who": "who", "chi": "who", "stats": "stats", "statistiche": "stats", "ranking": "ranking", "classifica": "ranking",
}
"""Parola (italiano e inglese) -> azione."""
NEEDS_STALLS = {"produce", "buy", "sell", "accept", "listings", "donate", "keep"}
"""Azioni che si fanno solo alle bancarelle."""


def _srv(ch: Creature) -> Any:
    """Il server (tipo libero: i test usano un finto)."""
    return ch.srv


def _in_stalls(ch: Creature) -> bool:
    """La stanza ha il flag `MARKET_STALLS`."""
    return "MARKET_STALLS" in {f.upper() for f in getattr(ch.room, "flags", ())}


def _protos(ch: Creature) -> list[Any]:
    """I prototipi degli oggetti di mercato del server."""
    manager = _srv(ch).object_manager
    return [p for p in manager.objects_protos.values() if rules.recipe(p) or p.object_type in rules.TYPES]


def _match(keywords: str, word: str) -> bool:
    """Una parola chiave di `keywords` inizia per `word`."""
    return any(k.startswith(word.lower()) for k in keywords.lower().split())


def _proto(ch: Creature, word: str) -> Any | None:
    """Il prototipo di mercato con questa parola chiave (o `#vnum`)."""
    return next((p for p in _protos(ch) if _match(p.keywords, word) or word == str(p.vnum)), None)


def _name(ch: Creature, vnum: int) -> str:
    """Descrizione breve del prototipo `vnum`."""
    proto = _srv(ch).object_manager.objects_protos.get(vnum)
    return proto.short_description if proto else str(vnum)


def _online(ch: Character, name: str) -> Character | None:
    """Il personaggio `name` se e' nel mondo."""
    found = [p.character for p in getattr(ch.srv, "pcs", {}).values() if getattr(p, "character", None)]
    return next((c for c in found if c.name.lower() == name.lower()), None)


def _price(words: tuple[str, ...]) -> int:
    """L'ultima parola come numero (0 se non lo e')."""
    return int(words[-1]) if words and is_uint(words[-1]) else 0


def _stall_line(ch: Creature, i: int, item: Object) -> str:
    """Una riga della bancarella."""
    state = ch.t(f"{P}.used") if item.state.get("traded") else ch.t(f"{P}.new")
    return f"{i:>3}. {text_for(ch, item.short_description)} [{state}]"


async def _save(*chars: Character) -> None:
    """Salva i personaggi toccati (come la banca: una transazione non si perde con un crash)."""
    for c in chars:
        await c.save_instance()


@async_command("market")
async def market(character: Character, *words: str) -> None:
    """Il mercato: raccolgo, produco, compro, vendo, accetto, inserzioni, dono, trattengo, bancarella, chi, statistiche, classifica.
    usage: market <collect|produce|buy|sell|accept|listings|donate|keep|stall|who|stats|ranking> [argomenti]
    """
    ch = character
    if not isinstance(ch, Character):
        return
    action = ACTIONS.get(words[0].lower()) if words else None
    args = words[1:]
    if action is None:
        ch.message(ch.t(f"{P}.usage"))
    elif (err := service.access(ch, full=False)) is not None:
        ch.message(ch.t(f"{P}.errors.{err}", level=balance.min_level, transactions=balance.licence_transactions))
    elif action in NEEDS_STALLS and not _in_stalls(ch):
        ch.message(ch.t(f"{P}.errors.not_stalls"))
    elif action in ("produce", "keep") and (err := service.access(ch)) is not None:
        ch.message(ch.t(f"{P}.errors.{err}", level=balance.min_level, transactions=balance.licence_transactions))
    else:
        await ACTION_HANDLERS[action](ch, args)
        await _save(ch)


async def _collect(ch: Character, args: tuple[str, ...]) -> None:
    """`market collect <oggetto>`: la materia prima a terra va nella bancarella."""
    item = next((o for o in ch.room.objects_present if args and _match(o.keywords, args[0])), None)
    if item is None:
        ch.message(ch.t(f"{P}.errors.no_item"))
    elif (err := service.collect(ch, item, ch.room.objects_present)) is not None:
        ch.message(ch.t(f"{P}.errors.{err}", level=balance.min_level, transactions=balance.licence_transactions))
    else:
        ch.message(ch.t(f"{P}.collect.ok", object=item.short_description))


async def _produce(ch: Character, args: tuple[str, ...]) -> None:
    """`market produce <oggetto>`: assembla i componenti della bancarella; se mancano dice la ricetta."""
    proto = _proto(ch, args[0]) if args else None
    product = service.make_object(ch, proto.vnum) if proto else None
    if product is None:
        ch.message(ch.t(f"{P}.errors.no_recipe"))
        return
    assert proto is not None
    err = service.produce(ch, product)
    if err == "missing":
        lines = [ch.t(f"{P}.produce.recipe", object=product.short_description)]
        lines += [ch.t(f"{P}.produce.ingredient", qty=q, object=_name(ch, v)) for v, q in (rules.recipe(proto) or MarketProto()).ingredients.items()]
        ch.tell(*lines)
    elif err:
        ch.message(ch.t(f"{P}.errors.{err}", level=balance.min_level, transactions=balance.licence_transactions))
    else:
        ch.message(ch.t(f"{P}.produce.ok", object=product.short_description))


def _announce(ch: Character, key: str, **params: Any) -> None:
    """Il rappresentante della Gilda avvisa chi e' in stanza."""
    for other in ch.room.characters_present:
        if isinstance(other, Character):
            other.message(other.t(f"{P}.{key}", **params))


async def _post(ch: Character, args: tuple[str, ...], kind: str) -> None:
    """`market sell|buy <oggetto> <prezzo>`: affigge un'inserzione."""
    price = _price(args)
    if len(args) < 2 or price <= 0:
        ch.message(ch.t(f"{P}.errors.price"))
        return
    if kind == "sell":
        item = next((o for o in service.stall(ch) if _match(o.keywords, args[0])), None)
        vnum = item.vnum if item else None
    else:
        proto = _proto(ch, args[0])
        vnum = proto.vnum if proto else None
    if vnum is None:
        ch.message(ch.t(f"{P}.errors.no_item"))
    elif (err := service.post(ch, ch.srv, kind, vnum, price)) is not None:
        ch.message(ch.t(f"{P}.errors.{err}", level=balance.min_level, transactions=balance.licence_transactions))
    else:
        ch.message(ch.t(f"{P}.post.ok"))
        _announce(ch, "post.announce", player=ch.name)


async def _sell(ch: Character, args: tuple[str, ...]) -> None:
    await _post(ch, args, "sell")


async def _buy(ch: Character, args: tuple[str, ...]) -> None:
    await _post(ch, args, "buy")


async def _listings(ch: Character, args: tuple[str, ...]) -> None:
    """`market listings`: le inserzioni delle ultime 4 ore; le proprie sono segnate con `*`."""
    rows = service.board_of(ch.srv).current()
    lines = [ch.t(f"{P}.listings.header", hours=balance.board_hours)]
    for i, ls in enumerate(rows, 1):
        lines.append(ch.t(f"{P}.listings.{ls.kind}", n=i, role=ch.t(f"{P}.listings.role_tags").split("|")[ls.role - 1], object=_name(ch, ls.vnum),
                          state=ch.t(f"{P}.used") if ls.used else ch.t(f"{P}.new"), price=ls.price, own="*" if ls.owner == ch.name else " "))
    ch.tell(*(lines if rows else [lines[0], ch.t(f"{P}.listings.none")]))


async def _accept(ch: Character, args: tuple[str, ...]) -> None:
    """`market accept <n>`: chiude un'inserzione. Se chi l'ha affissa e' qui la compravendita si fa subito, altrimenti lo si avvisa."""
    rows = service.board_of(ch.srv).current()
    if not args or not is_uint(args[0]) or not 1 <= int(args[0]) <= len(rows):
        ch.message(ch.t(f"{P}.errors.no_listing"))
        return
    ls = rows[int(args[0]) - 1]
    owner = _online(ch, ls.owner)
    if ls.owner == ch.name:
        ch.message(ch.t(f"{P}.errors.self"))
    elif owner is None or owner.room is not ch.room:
        if owner is not None:
            owner.message(owner.t(f"{P}.accept.interested", player=ch.name, n=int(args[0])))
        ch.message(ch.t(f"{P}.accept.wait", player=ls.owner))
    else:
        seller, buyer = (owner, ch) if ls.kind == "sell" else (ch, owner)
        if (err := service.trade(seller, buyer, ls.vnum, ls.used, ls.price)) is not None:
            ch.message(ch.t(f"{P}.errors.{err}", level=balance.min_level, transactions=balance.licence_transactions))
            return
        rows.remove(ls)
        for who in (ch, owner):
            who.message(who.t(f"{P}.accept.done", object=_name(ch, ls.vnum), price=ls.price))
        await _save(owner)


async def _donate(ch: Character, args: tuple[str, ...]) -> None:
    """`market donate <oggetto>`: l'oggetto va alla Gilda dei Mercanti, senza ritorno."""
    items = service.stall(ch)
    index = next((i for i, o in enumerate(items) if args and _match(o.keywords, args[0])), -1)
    if (err := service.donate(ch, index)) is not None:
        ch.message(ch.t(f"{P}.errors.{err}", level=balance.min_level, transactions=balance.licence_transactions))
    else:
        ch.message(ch.t(f"{P}.donate.ok", object=items[index].short_description))


async def _keep(ch: Character, args: tuple[str, ...]) -> None:
    """`market keep <oggetto>`: il Mercante tiene per se' un oggetto da mercante."""
    items = service.stall(ch)
    index = next((i for i, o in enumerate(items) if args and _match(o.keywords, args[0])), -1)
    if (err := service.keep(ch, index)) is not None:
        ch.message(ch.t(f"{P}.errors.{err}", level=balance.min_level, transactions=balance.licence_transactions))
    else:
        ch.message(ch.t(f"{P}.keep.ok", object=items[index].short_description))


async def _stall(ch: Character, args: tuple[str, ...]) -> None:
    """`market stall`: la propria bancarella."""
    items = service.stall(ch)
    ch.tell(ch.t(f"{P}.stall.header", n=len(items), limit=balance.stall_limit),
            *(_stall_line(ch, i, o) for i, o in enumerate(items, 1)))


async def _who(ch: Character, args: tuple[str, ...]) -> None:
    """`market who`: ruolo di mercato dei giocatori connessi che si vedono."""
    lines = [ch.t(f"{P}.who.header")]
    for p in getattr(ch.srv, "pcs", {}).values():
        other = getattr(p, "character", None)
        if isinstance(other, Character) and can_see(ch, other) and (r := service.role(other)) > 0:
            lines.append(ch.t(f"{P}.who.row", name=other.name, role=ch.t(f"{P}.roles.{r}")))
    ch.tell(*lines)


async def _stats(ch: Character, args: tuple[str, ...]) -> None:
    """`market stats`: ruolo, punti, prossimo ruolo, prestigio e licenza."""
    m, r = service.market_of(ch), service.role(ch)
    lines = [ch.t(f"{P}.stats.role", role=ch.t(f"{P}.roles.{r}")), ch.t(f"{P}.stats.points", points=m["points"])]
    if (nxt := rules.next_role(ch.level, m["points"])) is not None:
        lines.append(ch.t(f"{P}.stats.next", role=ch.t(f"{P}.roles.{nxt[0]}"), points=nxt[1], level=nxt[2]))
    lines += [ch.t(f"{P}.stats.prestige", prestige=m["prestige"], best=m["best"]),
              ch.t(f"{P}.stats.activity", **m["stats"])]
    if m.get("licence"):
        state = "suspended" if rules.licence_suspended(m, service.now()) else "active"
        lines.append(ch.t(f"{P}.stats.licence_{state}", since=m["licence"][:10], done=m["traded"], need=balance.licence_transactions,
                          kept=m["kept"], keep=balance.keep_limit))
    ch.tell(*lines)


async def _ranking(ch: Character, args: tuple[str, ...]) -> None:
    """`market ranking`: classifica normale (prestigio attuale) e albo d'oro (massimo prestigio a fine licenza), prime 10 posizioni."""

    async with _srv(ch).get_session() as session:
        rows = (await session.execute(select(PlayerCharacter.name, MarketState.data).join(MarketState, MarketState.character_id == PlayerCharacter.id))).all()
    markets = {name: m for name, m in rows if m}
    for p in getattr(ch.srv, "pcs", {}).values():  # chi e' connesso ha lo stato piu' recente
        if isinstance(c := getattr(p, "character", None), Character) and c.ext["market"].data:
            markets[c.name] = c.ext["market"].data
    lines = [ch.t(f"{P}.ranking.header")]
    for key, title in (("prestige", "current"), ("best", "hall")):
        top = sorted(((m.get(key, 0), name) for name, m in markets.items() if m.get(key, 0) > 0), reverse=True)[:10]
        lines.append(ch.t(f"{P}.ranking.{title}"))
        lines += [ch.t(f"{P}.ranking.row", pos=i, name=name, value=value) for i, (value, name) in enumerate(top, 1)] or [ch.t(f"{P}.ranking.none")]
    ch.tell(*lines)


ACTION_HANDLERS = {
    "collect": _collect, "produce": _produce, "buy": _buy, "sell": _sell, "accept": _accept, "listings": _listings,
    "donate": _donate, "keep": _keep, "stall": _stall, "who": _who, "stats": _stats, "ranking": _ranking,
}
