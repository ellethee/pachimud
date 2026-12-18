"""Cavalcature (manuale del giocatore 9.4): `steed` (`cavalcatura`) con i suoi sotto-comandi, e `tie` (`lego`).

Il comando personale gestisce solo le cavalcature personali (e quella in affitto); le regole stanno in `mount/personal.py`
(`docs/cavalcature.md`)."""

from typing import Any

from pachimud.character.character import Character
from pachimud.character.creature import Creature, is_mob
from pachimud.character.saving import is_immortal
from pachimud.config.balance import balance
from pachimud.config.schema.pachimud import MountsConfig
from pachimud.mount import personal
from pachimud.mount.schema import StableProto
from pachimud.zone.room.flag_helpers import room_has_flag
from pachimud.zone.room.room import can_see

from .registry import CommandWithInfos, command, command_interceptor
from pachimud.common.helpers.numbers import is_uint
from pachimud.character.riding import is_rideable
from pachimud.common.helpers.target import find_item

GROUP = "mounts"
GROUP_DESCRIPTION = "Cavalcature"
P = f"commands.{GROUP}"
SUBCOMMANDS = (("lista", "list"), ("chiamo", "call"), ("congedo", "dismiss"), ("nome", "name"), ("colore", "color"),
               ("statistiche", "stats"), ("equipaggiamento", "equipment"), ("assicurazione", "insurance"), ("sacrificio", "sacrifice"),
               ("affitto", "rent"), ("nutri", "feed"), ("approva", "approve"), ("rifiuta", "reject"))
"""I sotto-comandi (nome italiano, nome inglese); basta l'inizio, se non e' ambiguo."""


@command_interceptor
def stable_sales(character: Creature, func: CommandWithInfos, args: list[str]) -> bool:
    """Un mob libero con `stable:` nella stanza risponde a `list` (le cavalcature in vendita) e a `buy <nome>` (ne compra una)."""
    from pachimud.mob.behavior import is_free  # in funzione: rompe un ciclo di import

    if func.name not in ("list", "buy") or not isinstance(character, Character) or character.room is None:
        return False
    stable = next((m.stable for m in character.room.characters_present
                   if is_mob(m) and getattr(m, "stable", None) is not None and is_free(m)), None)
    if stable is None:
        return False
    _sell(character, stable, func.name, args)
    return True


def _sell(who: Character, stable: StableProto, name: str, args: list[str]) -> None:
    """La risposta dello stalliere a `list` o `buy`."""
    key = "mounts.stable"
    if (why := personal.refusal(who, stable)) is not None:
        who.message(who.t(f"{key}.{why}", ride=stable.min_ride))
        return
    protos = who.srv.mob_manager.mobs_protos
    if name == "list":
        lines = [who.t(f"{key}.header")]
        for item in stable.mounts:
            proto = protos.get(item.mob)
            lines.append(who.t(f"{key}.line", name=proto.short_description if proto else item.mob, level=proto.level if proto else 0,
                               price=item.price))
        who.tell(*lines)
        return
    item = personal.find_mount(stable, args[0], who.srv) if args else None
    if item is None:
        who.message(who.t(f"{key}.no_such"))
        return
    outcome = personal.buy(who, stable, item)
    proto = protos.get(item.mob)
    who.message(who.t(f"{key}.{outcome}", name=proto.short_description if proto else item.mob, price=item.price, max=balance.mounts.max_owned))


def _keeper(ch: Creature) -> Any:
    """Uno stalliere (mob con `stable`) nella stanza di `ch`: i box dove si puo' richiamare una cavalcatura."""
    return next((m for m in ch.room.characters_present if getattr(m, "stable", None)), None)


def _sub(word: str) -> str | None:
    """Il sotto-comando (nome italiano) che `word` indica, se uno solo."""
    found = {it for it, en in SUBCOMMANDS if it.startswith(word.lower()) or en.startswith(word.lower())}
    return found.pop() if len(found) == 1 else None


def _select(ch: Character, word: str) -> int | None:
    """L'indice della cavalcatura personale col nome (o le parole chiave del prototipo) `word`."""
    for i, rec in enumerate(personal.owned(ch)):
        proto = ch.srv.mob_manager.mobs_protos.get(rec["mob"])
        names = [rec["name"].lower()] + (proto.keywords.lower().split() if proto else [])
        if any(n.startswith(word.lower()) for n in names if n):
            return i
    return None


@command("steed")
def steed(character: Creature, *words: str) -> None:
    """Gestisce le tue cavalcature personali: lista, chiamo [nome], congedo, nome <testo>, colore [numero], statistiche, equipaggiamento [nome], assicurazione [nome], nutri <cibo>, affitto <nome>, sacrificio <nome>.
    usage: steed <lista|chiamo|congedo|nome|colore|statistiche|equipaggiamento|assicurazione|nutri|affitto|sacrificio> [argomenti]
    """
    ch = character
    if not isinstance(ch, Character) or ch.player is None:
        return
    sub = _sub(words[0]) if words else None
    if sub is None:
        ch.message(ch.t(f"{P}.steed.usage"))
        return
    rest = words[1:]
    {"lista": _list, "chiamo": _call, "congedo": _dismiss, "nome": _name, "colore": _color, "statistiche": _stats,
     "equipaggiamento": _equipment, "assicurazione": _insurance, "sacrificio": _sacrifice, "affitto": _rent, "nutri": _feed,
     "approva": _approve, "rifiuta": _reject}[sub](ch, *rest)


def _list(ch: Character, *_: str) -> None:
    """`cavalcatura lista`: le cavalcature acquistate, con quella in circolazione e quelle morte."""
    records = personal.owned(ch)
    if not records:
        ch.message(ch.t(f"{P}.steed.none"))
        return
    active = personal.state(ch)["active"]
    lines = [ch.t(f"{P}.steed.list.header", count=len(records), max=balance.mounts.max_owned)]
    for i, rec in enumerate(records):
        state = "dead" if rec["dead"] else "active" if i == active else "box"
        lines.append(ch.t(f"{P}.steed.list.line", name=personal.display_name(ch, rec), state=ch.t(f"{P}.steed.state.{state}")))
    ch.tell(*lines)


def _call(ch: Character, *words: str) -> None:
    """`cavalcatura chiamo [nome]`: la cavalcatura arriva nella stanza (ai box delle stalle o in wilderness, manuale 9.4.9.2)."""
    if _keeper(ch) is None and "wild" not in ch.room.ext:
        ch.message(ch.t(f"{P}.steed.call.not_here"))
        return
    if ch.active_mount is not None:
        mob = ch.active_mount
        mob.room.characters_present.remove(mob)
        mob.room = ch.room
        ch.message(ch.t(f"{P}.steed.call.arrived", name=mob.short_description))
        return
    index = _select(ch, words[0]) if words else None
    if index is None:
        ch.message(ch.t(f"{P}.steed.call.which"))
    elif personal.owned(ch)[index]["dead"]:
        ch.message(ch.t(f"{P}.steed.call.dead"))
    elif (mob := personal.summon(ch, index)) is None:
        ch.message(ch.t(f"{P}.steed.call.gone"))
    else:
        ch.room.echo(f"{P}.steed.call.room", exclude=[ch], name=mob.short_description)
        ch.message(ch.t(f"{P}.steed.call.arrived", name=mob.short_description))


def _dismiss(ch: Character, *_: str) -> None:
    """`cavalcatura congedo`: la cavalcatura attiva (non in combattimento) torna al box."""
    mob = ch.active_mount
    if mob is None:
        ch.message(ch.t(f"{P}.steed.dismiss.none"))
    elif mob.fighting is not None:
        ch.message(ch.t(f"{P}.steed.dismiss.fighting"))
    else:
        name = mob.short_description
        personal.park(ch)
        ch.message(ch.t(f"{P}.steed.dismiss.done", name=name))


def _active(ch: Character) -> dict[str, Any] | None:
    """Il record della cavalcatura attiva, o avvisa che non ce n'e'."""
    record = personal.active_record(ch)
    if ch.active_mount is not None and ch.active_mount.rent_price:
        ch.message(ch.t(f"{P}.steed.rent.not_yours"))
        return None
    if record is None or ch.active_mount is None:
        ch.message(ch.t(f"{P}.steed.dismiss.none"))
        return None
    return record


def _need_keeper(ch: Character) -> Any:
    """Lo stalliere nella stanza, o avvisa che qui non c'e'."""
    keeper = _keeper(ch)
    if keeper is None:
        ch.message(ch.t(f"{P}.steed.no_keeper"))
    return keeper


def _config(ch: Character) -> MountsConfig:
    """La sezione `mounts:` della configurazione (quella di default se il server non ne ha una, come nei test)."""
    cfg = getattr(getattr(ch.srv, "cfg", None), "mounts", None)
    return cfg if isinstance(cfg, MountsConfig) else MountsConfig()


def _rename(ch: Character, record: dict[str, Any], name: str) -> None:
    """Applica il nome al record e, se e' quella in circolazione, al mob."""
    record["name"] = name
    mob = ch.active_mount
    if mob is not None and personal.active_record(ch) is record:
        mob.name = name
        mob.keywords = f"{mob.keywords} {name}"


def _name(ch: Character, *words: str) -> None:
    """`cavalcatura nome <testo>`: da' un nome alla cavalcatura attiva, a pagamento, dallo stalliere. Con `mounts.name_approval`
    il nome aspetta che un immortale lo approvi."""
    if (record := _active(ch)) is None or (keeper := _need_keeper(ch)) is None:
        return
    name = " ".join(words).strip()
    if not name or not name.replace(" ", "").isalpha() or len(name) > 20:
        ch.message(ch.t(f"{P}.steed.name.usage"))
    elif record.get("pending_name"):
        ch.message(ch.t(f"{P}.steed.name.waiting", name=record["pending_name"][0]))
    elif ch.gold < (cost := keeper.stable.name_cost):
        ch.message(ch.t(f"{P}.steed.no_money", cost=cost))
    elif _config(ch).name_approval:
        ch.gold -= cost
        record["pending_name"] = [name.capitalize(), cost]
        ch.message(ch.t(f"{P}.steed.name.pending", name=name.capitalize()))
        for player in list(ch.srv.pcs.values()):
            other = getattr(player, "character", None)
            if other is not None and is_immortal(other):
                other.message(other.t(f"{P}.steed.name.request", player=ch.name, name=name.capitalize()))
    else:
        ch.gold -= cost
        _rename(ch, record, name.capitalize())
        ch.message(ch.t(f"{P}.steed.name.done", name=record["name"]))


def _decide(ch: Character, words: tuple[str, ...], approve: bool) -> None:
    """`cavalcatura approva|rifiuta <giocatore>` (immortali): il nome in attesa di un giocatore connesso; chi e' rifiutato e' rimborsato."""
    if not is_immortal(ch):
        ch.message(ch.t("errors.level_required"))
        return
    wanted = words[0].lower() if words else ""
    target = next((c for p in list(ch.srv.pcs.values())
                   if (c := getattr(p, "character", None)) is not None and c.name.lower() == wanted), None)
    record = next((r for r in personal.owned(target) if r.get("pending_name")), None) if target else None
    if target is None or record is None:
        ch.message(ch.t(f"{P}.steed.name.no_request"))
        return
    name, cost = record.pop("pending_name")
    if approve:
        _rename(target, record, name)
    else:
        target.gold += cost
    key = "approved" if approve else "rejected"
    target.message(target.t(f"{P}.steed.name.{key}", name=name))
    ch.message(ch.t(f"{P}.steed.name.decided", player=target.name, name=name))


def _approve(ch: Character, *words: str) -> None:
    """`cavalcatura approva <giocatore>`."""
    _decide(ch, words, True)


def _reject(ch: Character, *words: str) -> None:
    """`cavalcatura rifiuta <giocatore>`."""
    _decide(ch, words, False)


def _gear_name(ch: Character, gear: dict[str, Any]) -> str:
    """Il nome di un finimento nella lingua di `ch`."""
    names = gear["name"]
    lang = getattr(ch.player, "language", None) or getattr(getattr(ch.srv, "cfg", None), "default_language", None)
    return names.get(lang or "", "") or next(iter(names.values()))


def _equipment(ch: Character, *words: str) -> None:
    """`cavalcatura equipaggiamento [nome]`: senza nome elenca cio' che ha addosso e cio' che lo stalliere vende; col nome lo compra."""
    if (record := _active(ch)) is None:
        return
    keeper = _keeper(ch)
    catalog = keeper.stable.gear if keeper is not None else []
    if not words:
        lines = [ch.t(f"{P}.steed.gear.worn")]
        lines += [ch.t(f"{P}.steed.gear.item", slot=ch.t(f"{P}.steed.gear.slot.{slot}"), name=_gear_name(ch, g))
                  for slot, g in record.get("gear", {}).items()] or [ch.t(f"{P}.steed.gear.nothing")]
        if catalog:
            lines.append(ch.t(f"{P}.steed.gear.sale"))
            lines += [ch.t(f"{P}.steed.gear.price", id=g.id, name=_gear_name(ch, g.model_dump()), price=g.price) for g in catalog]
        ch.tell(*lines)
        return
    item = next((g for g in catalog if g.id.startswith(words[0].lower())), None)
    if keeper is None:
        ch.message(ch.t(f"{P}.steed.no_keeper"))
    elif item is None:
        ch.message(ch.t(f"{P}.steed.gear.no_such"))
    elif ch.gold < item.price:
        ch.message(ch.t(f"{P}.steed.no_money", cost=item.price))
    else:
        ch.gold -= item.price
        record.setdefault("gear", {})[item.slot] = item.model_dump()
        personal.apply_bonuses(ch.active_mount, record)
        ch.message(ch.t(f"{P}.steed.gear.bought", name=_gear_name(ch, item.model_dump()), price=item.price))


def _insurance(ch: Character, *words: str) -> None:
    """`cavalcatura assicurazione [nome]`: in banca, assicura una cavalcatura contro la morte (vale una volta)."""
    if not room_has_flag(ch.room, "BANK"):
        ch.message(ch.t(f"{P}.steed.insurance.not_bank"))
        return
    index = _select(ch, words[0]) if words else personal.state(ch)["active"]
    record = personal.owned(ch)[index] if index is not None else None
    sold = personal.stable_of(record["mob"], ch.srv) if record else None
    if record is None or sold is None:
        ch.message(ch.t(f"{P}.steed.insurance.which"))
    elif record["dead"]:
        ch.message(ch.t(f"{P}.steed.call.dead"))
    elif record.get("insured"):
        ch.message(ch.t(f"{P}.steed.insurance.already"))
    elif ch.gold < (cost := sold[1].price * sold[0].insurance_percent // 100):
        ch.message(ch.t(f"{P}.steed.no_money", cost=cost))
    else:
        ch.gold -= cost
        record["insured"] = True
        ch.message(ch.t(f"{P}.steed.insurance.done", name=personal.display_name(ch, record), cost=cost))


def _rent(ch: Character, *words: str) -> None:
    """`cavalcatura affitto <nome>`: affitta dallo stalliere, si paga a ogni ora di gioco; `congedo` la rende."""
    if (keeper := _need_keeper(ch)) is None:
        return
    item = personal.find_mount(keeper.stable, words[0], ch.srv) if words else None
    if item is None:
        lines = [ch.t(f"{P}.steed.rent.header")]
        for offer in keeper.stable.mounts:
            proto = ch.srv.mob_manager.mobs_protos.get(offer.mob)
            if offer.rent and proto:
                lines.append(ch.t(f"{P}.steed.rent.line", name=proto.short_description, price=offer.rent))
        ch.tell(*lines)
        return
    outcome = personal.rent(ch, item)
    if outcome == "done":
        ch.room.echo(f"{P}.steed.call.room", exclude=[ch], name=ch.active_mount.short_description)
        ch.message(ch.t(f"{P}.steed.rent.done", name=ch.active_mount.short_description, price=item.rent))
    else:
        ch.message(ch.t(f"{P}.steed.rent.{outcome}", cost=item.rent))


def _feed(ch: Character, *words: str) -> None:
    """`cavalcatura nutri <cibo>`: la cavalcatura attiva mangia un cibo per cavalcature e ne ha gli effetti per un po'."""
    if (record := _active(ch)) is None:
        return
    food = find_item(ch.inventory, words[0]) if words else None
    mob = ch.active_mount
    if food is None:
        ch.message(ch.t(f"{P}.steed.feed.what"))
    elif food.proto.object_type != personal.FOOD:
        ch.message(ch.t(f"{P}.steed.feed.refuses", name=mob.short_description))
    elif mob.room is not ch.room:
        ch.message(ch.t(f"{P}.steed.feed.away"))
    else:
        ch.inventory.remove(food)
        personal.feed(mob, personal.food_mods(food.affects), getattr(food.proto, "hours", 24))
        ch.message(ch.t(f"{P}.steed.feed.done", name=personal.display_name(ch, record), food=food.short_description))


def _color(ch: Character, *words: str) -> None:
    """`cavalcatura colore [numero]`: senza numero elenca i colori, con il numero cambia il manto (a pagamento)."""
    if (record := _active(ch)) is None or (keeper := _need_keeper(ch)) is None:
        return
    if not words or not is_uint(words[0]) or not 1 <= int(words[0]) <= len(balance.mounts.colors):
        ch.tell(ch.t(f"{P}.steed.color.header"), *(ch.t(f"{P}.steed.color.line", number=i, color=ch.t(f"mounts.color.{c}")) for i, c in enumerate(balance.mounts.colors, 1)))
    elif ch.gold < (cost := keeper.stable.color_cost):
        ch.message(ch.t(f"{P}.steed.no_money", cost=cost))
    else:
        ch.gold -= cost
        record["color"] = balance.mounts.colors[int(words[0]) - 1]
        ch.message(ch.t(f"{P}.steed.color.done", color=ch.t(f"mounts.color.{record['color']}")))


def _stats(ch: Character, *_: str) -> None:
    """`cavalcatura statistiche`: informazioni e punti della cavalcatura attiva."""
    mob = ch.active_mount
    if mob is not None and mob.rent_price:
        ch.message(ch.t(f"{P}.steed.rent.stats", name=mob.short_description, price=mob.rent_price, hp=mob.hit_points_current,
                        hp_max=mob.hit_points_max, mv=mob.move_current, mv_max=mob.move_max))
        return
    if (record := _active(ch)) is None or mob is None:
        return
    ch.tell(ch.t(f"{P}.steed.stats", name=personal.display_name(ch, record), color=ch.t(f"mounts.color.{record['color']}"), level=mob.level,
                 hp=mob.hit_points_current, hp_max=mob.hit_points_max, mv=mob.move_current, mv_max=mob.move_max))


def _sacrifice(ch: Character, *words: str) -> None:
    """`cavalcatura sacrificio <nome>`: la cavalcatura se ne va per sempre, con tutto quello che aveva."""
    index = _select(ch, words[0]) if words else None
    if index is None:
        ch.message(ch.t(f"{P}.steed.sacrifice.which"))
        return
    name = personal.display_name(ch, personal.owned(ch)[index])
    personal.sacrifice(ch, index)
    ch.message(ch.t(f"{P}.steed.sacrifice.done", name=name))


@command("tie")
def tie(character: Creature, *words: str) -> None:
    """Lega le redini di una cavalcatura a un ramo o a una roccia: resta ferma e solo chi l'ha legata puo' montarla.
    usage: tie <cavalcatura>
    """

    ch = character
    target = next((c for c in ch.room.characters_present if words and c is not ch and is_mob(c) and can_see(ch, c)
                   and any(k.startswith(words[0].lower()) for k in getattr(c, "keywords", "").lower().split())), None)
    if target is None:
        ch.message(ch.t(f"{P}.tie.not_here"))
    elif not is_rideable(target) or getattr(target, "mount_owner", None) not in (None, ch.name):
        ch.message(ch.t(f"{P}.tie.cannot", target=target.name))
    elif target.ridden_by is not None:
        ch.message(ch.t(f"{P}.tie.ridden", target=target.name))
    else:
        target.tied_by = ch.name
        ch.qrm(to_me=f"{P}.tie.done", to_room=f"{P}.tie.room", params={"target": target.name})
