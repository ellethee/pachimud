"""Cavalcature (manuale del giocatore 9.4): `steed` (`cavalcatura`) con i suoi sotto-comandi, e `tie` (`lego`).

Il comando personale gestisce solo le cavalcature personali; le regole stanno in `mount/personal.py` (`docs/cavalcature.md`).
Non ci sono ancora `equipaggiamento` (finimenti) e `assicurazione`: rispondono che non sono disponibili."""

from typing import Any

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.mount import personal
from pachimud.zone.room.room import can_see

from .registry import command
from pachimud.common.helpers.numbers import is_uint
from pachimud.character.riding import is_rideable

GROUP = "mounts"
GROUP_DESCRIPTION = "Cavalcature"
P = f"commands.{GROUP}"
SUBCOMMANDS = (("lista", "list"), ("chiamo", "call"), ("congedo", "dismiss"), ("nome", "name"), ("colore", "color"),
               ("statistiche", "stats"), ("equipaggiamento", "equipment"), ("assicurazione", "insurance"), ("sacrificio", "sacrifice"))
"""I sotto-comandi (nome italiano, nome inglese); basta l'inizio, se non e' ambiguo."""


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
        proto = ch.srv.mob_manager.mobs_protos.get(rec["mob"])  # type: ignore[union-attr]
        names = [rec["name"].lower()] + (proto.keywords.lower().split() if proto else [])
        if any(n.startswith(word.lower()) for n in names if n):
            return i
    return None


@command("steed")
def steed(character: Creature, *words: str) -> None:
    """Gestisce le tue cavalcature personali: lista, chiamo [nome], congedo, nome <testo>, colore [numero], statistiche, sacrificio <nome>.
    usage: steed <lista|chiamo|congedo|nome|colore|statistiche|sacrificio> [argomenti]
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
     "sacrificio": _sacrifice}.get(sub, _unavailable)(ch, *rest)


def _unavailable(ch: Character, *_: str) -> None:
    """Finimenti e assicurazione: non ancora disponibili."""
    ch.message(ch.t(f"{P}.steed.unavailable"))


def _list(ch: Character, *_: str) -> None:
    """`cavalcatura lista`: le cavalcature acquistate, con quella in circolazione e quelle morte."""
    records = personal.owned(ch)
    if not records:
        ch.message(ch.t(f"{P}.steed.none"))
        return
    active = personal.state(ch)["active"]
    lines = [ch.t(f"{P}.steed.list.header", count=len(records), max=personal.MAX_OWNED)]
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
    if record is None or ch.active_mount is None:
        ch.message(ch.t(f"{P}.steed.dismiss.none"))
        return None
    return record


def _price(ch: Character, field: str) -> int:
    """Il costo dello stalliere nella stanza (0 se non c'e': il manuale non dice la cifra)."""
    keeper = _keeper(ch)
    return getattr(keeper.stable, field, 0) if keeper is not None else 0


def _name(ch: Character, *words: str) -> None:
    """`cavalcatura nome <testo>`: da' un nome alla cavalcatura attiva, a pagamento. Il manuale dice che il nome va autorizzato dagli
    Immortali: qui vale subito."""
    if (record := _active(ch)) is None:
        return
    name = " ".join(words).strip()
    if not name or not name.replace(" ", "").isalpha() or len(name) > 20:
        ch.message(ch.t(f"{P}.steed.name.usage"))
    elif ch.gold < (cost := _price(ch, "name_cost")):
        ch.message(ch.t(f"{P}.steed.no_money", cost=cost))
    else:
        ch.gold -= cost
        record["name"] = name.capitalize()
        ch.active_mount.name = record["name"]
        ch.active_mount.keywords = f"{ch.active_mount.keywords} {record['name']}"
        ch.message(ch.t(f"{P}.steed.name.done", name=record["name"]))


def _color(ch: Character, *words: str) -> None:
    """`cavalcatura colore [numero]`: senza numero elenca i colori, con il numero cambia il manto (a pagamento)."""
    if (record := _active(ch)) is None:
        return
    if not words or not is_uint(words[0]) or not 1 <= int(words[0]) <= len(personal.COLORS):
        ch.tell(ch.t(f"{P}.steed.color.header"), *(ch.t(f"{P}.steed.color.line", number=i, color=c) for i, c in enumerate(personal.COLORS, 1)))
    elif ch.gold < (cost := _price(ch, "color_cost")):
        ch.message(ch.t(f"{P}.steed.no_money", cost=cost))
    else:
        ch.gold -= cost
        record["color"] = personal.COLORS[int(words[0]) - 1]
        ch.message(ch.t(f"{P}.steed.color.done", color=record["color"]))


def _stats(ch: Character, *_: str) -> None:
    """`cavalcatura statistiche`: informazioni e punti della cavalcatura attiva."""
    if (record := _active(ch)) is None:
        return
    mob = ch.active_mount
    ch.tell(ch.t(f"{P}.steed.stats", name=personal.display_name(ch, record), color=record["color"], level=mob.level,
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
    target = next((c for c in ch.room.characters_present if words and c is not ch and c.is_mob and can_see(ch, c)
                   and any(k.startswith(words[0].lower()) for k in getattr(c, "keywords", "").lower().split())), None)
    if target is None:
        ch.message(ch.t(f"{P}.tie.not_here"))
    elif not is_rideable(target) or getattr(target, "mount_owner", None) not in (None, ch.name):
        ch.message(ch.t(f"{P}.tie.cannot", target=target.name))
    elif target.ridden_by is not None:
        ch.message(ch.t(f"{P}.tie.ridden", target=target.name))
    else:
        target.tied_by = ch.name  # type: ignore[attr-defined]
        ch.qrm(to_me=f"{P}.tie.done", to_room=f"{P}.tie.room", params={"target": target.name})
