"""Rune e oggetti speciali (manuale del giocatore 7.8-7.12 e 10.1.3): `runes`, `runed` (`runati`), `sacrifice`
(`sacrifico`) e, per gli Immortali, `giverunes` e `runeobject`.

Il listino delle rune (cosa si compra e a che prezzo) e' online e non e' nel manuale: gli Immortali assegnano le rune e runano
l'oggetto a mano. Oggetti personali: `state["owner"]`; runati: anche `state["runed"]`; solo il proprietario li indossa, e un mob non li
raccoglie. Non implementati: `modifico` (colori), indistruttibilita' dal Fato, `recupero corpo` (pagina 55-56, rune di pietra)."""

from __future__ import annotations

from typing import Any

from pachimud.api import async_command, command, ext_of, requires_level
from pachimud.character import equipment as eq
from pachimud.character.character import Character, cap_counter
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.character.saving import is_immortal
from pachimud.common.helpers.target import find_item
from pachimud.command.wiz import IMPLEMENTOR, _find_char
from pachimud.common.helpers.numbers import is_int
from pachimud.mount import personal
from pachimud.extras.runes.service import all_objects, rune_object, runed_objects

GROUP = "runes"
GROUP_DESCRIPTION = "Rune"
P = f"commands.{GROUP}"


@command("runes", min_position=Position.DEAD)
def runes(character: Creature, *_: str) -> None:
    """Le rune accumulate e quanti oggetti runati hai. (rune)
    usage: runes
    """
    character.message(character.t(f"{P}.show", runes=state.runes if (state := ext_of(character, "runes")) else 0, objects=len(runed_objects(character))))


@command("runed", aliases=("runati",), min_position=Position.DEAD)
def runed(character: Creature, *_: str) -> None:
    """Elenca i tuoi oggetti runati. (runati)
    usage: runed
    """
    items = runed_objects(character)
    lines = [f"  {o.short_description}" for o in items] or [character.t(f"{P}.runed.none")]
    character.tell(character.t(f"{P}.runed.header"), *lines)


@command("sacrifice", aliases=("sacrifico",), min_position=Position.RESTING)
def sacrifice(character: Creature, *words: str) -> None:
    """Sacrifica un oggetto agli Immortali, senza ritorno (in inventario o a terra); un oggetto personale solo il proprietario, uno
    di clan solo i membri. (sacrifico)
    usage: sacrifice <oggetto>
    """
    ch = character
    if not words:
        ch.message(ch.t(f"{P}.sacrifice.what"))
        return
    item = find_item(ch.inventory, words[0])
    pool = ch.inventory
    if item is None:
        item, pool = find_item(ch.room.objects_present, words[0]), ch.room.objects_present
    if item is None:
        ch.message(ch.t(f"{P}.sacrifice.nothing"))
    elif eq.owner_refuses(ch, item) or eq.clan_refuses(ch, item):
        ch.message(ch.t(f"{P}.sacrifice.refused"))
    elif item.no_drop and not is_immortal(ch):
        ch.message(ch.t("commands.misc.junk.cursed"))
    else:
        pool.remove(item)
        ch.qrm(to_me=f"{P}.sacrifice.me", to_room=f"{P}.sacrifice.room", params={"what": item.short_description})


@async_command("giverunes", min_position=Position.DEAD)
@requires_level(IMPLEMENTOR)
async def giverunes(character: Creature, *words: str) -> None:
    """Immortali: dà (o toglie, con un numero negativo) rune a un giocatore connesso.
    usage: giverunes <nome> <rune>
    """
    target = _find_char(character, words[0]) if words else None
    if len(words) < 2 or not is_int(words[1]):
        character.message(character.t(f"{P}.give.usage"))
    elif not isinstance(target, Character):
        character.message(character.t(f"{P}.give.nobody"))
    else:
        state = target.ext["runes"]
        state.runes = cap_counter(state.runes + int(words[1]), "runes", target.name)  # colonna a 32 bit come monete ed esperienza
        character.message(character.t(f"{P}.give.done", player=target.name, runes=state.runes))
        await target.save_instance()


@command("runeobject", min_position=Position.DEAD)
@requires_level(IMPLEMENTOR)
def runeobject(character: Creature, *words: str) -> None:
    """Immortali: runa un oggetto che un giocatore ha con se', rendendolo suo (solo se runabile).
    usage: runeobject <nome> <oggetto>
    """
    target = _find_char(character, words[0]) if words else None
    item: Any = find_item(all_objects(target), words[1]) if len(words) > 1 and target is not None else None
    if item is None:
        character.message(character.t(f"{P}.rune.usage"))
    elif (err := rune_object(item, target)) is not None:  # type: ignore[arg-type]
        character.message(character.t(f"{P}.errors.{err}"))
    else:
        character.message(character.t(f"{P}.rune.done", object=item.short_description, player=target.name))  # type: ignore[union-attr]


@async_command("runemount", aliases=("runacavalcatura",), min_position=Position.RESTING)
async def runemount(character: Creature, *_: str) -> None:
    """Spende una runa sulla cavalcatura personale in circolazione: punti ferita e movimento in piu', per sempre. (runacavalcatura)
    usage: runemount
    """
    ch = character
    if not isinstance(ch, Character):
        return
    record = personal.active_record(ch)
    state = ext_of(ch, "runes")
    sold = personal.stable_of(record["mob"], ch.srv) if record else None
    if record is None or sold is None or ch.active_mount is None:
        ch.message(ch.t(f"{P}.mount.none"))
    elif record.get("runes", 0) >= sold[0].max_runes:
        ch.message(ch.t(f"{P}.mount.full", max=sold[0].max_runes))
    elif state is None or state.runes < 1:
        ch.message(ch.t(f"{P}.mount.no_runes"))
    else:
        state.runes -= 1
        record["runes"] = record.get("runes", 0) + 1
        record["rune_hp"] = record.get("rune_hp", 0) + sold[0].rune_hp
        record["rune_mv"] = record.get("rune_mv", 0) + sold[0].rune_mv
        personal.apply_bonuses(ch.active_mount, record)
        ch.message(ch.t(f"{P}.mount.done", hp=sold[0].rune_hp, mv=sold[0].rune_mv, count=record["runes"], max=sold[0].max_runes))
        await ch.save_instance()
