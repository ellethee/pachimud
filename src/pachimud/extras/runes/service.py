"""Le regole delle rune e degli oggetti runati (manuale 7.8-7.12): chi ha cosa addosso, perche' un oggetto non si puo' runare, come si runa."""

from __future__ import annotations

from pachimud import objectives
from pachimud.character.creature import Creature
from pachimud.object.object import Object


def all_objects(ch: Creature) -> list[Object]:
    """Tutto cio' che `ch` ha addosso, in inventario, nella cassetta di sicurezza e nei contenitori."""
    def walk(items: list[Object]) -> list[Object]:
        return [x for o in items for x in (o, *walk(o.contents))]

    return walk([*ch.inventory, *ch.equipped.values(), *(getattr(ch, "safe_box", None) or [])])


def runed_objects(ch: Creature) -> list[Object]:
    """Gli oggetti runati di `ch` (proprietario `ch`)."""
    return [o for o in all_objects(ch) if o.is_runed and o.owner == ch.name.lower()]


def rune_block(item: Object) -> str | None:
    """Perche' `item` non si puo' runare (manuale 7.11), come chiave di `commands.runes.errors`, o `None` se si puo'."""
    if item.has_extra("NO_RUNES"):
        return "no_runes"
    if item.proto.rarity != "common":
        return "rare"
    if item.is_runed:
        return "runed"
    if item.is_reforged:
        return "reforged"
    if item.has_extra("CLAN_ONLY") or getattr(item.proto, "clan_id", None):
        return "clan"
    if item.state.get("reward"):
        return "reward"
    return None


def rune_object(item: Object, owner: Creature) -> str | None:
    """Runa `item` per `owner` (lo rende suo in modo esclusivo); ritorna la chiave di errore o `None`."""
    if (err := rune_block(item)) is not None:
        return err
    item.state.update(runed=True, owner=owner.name.lower())
    objectives.add(owner, "runed_objects")  # STILISTA
    return None
