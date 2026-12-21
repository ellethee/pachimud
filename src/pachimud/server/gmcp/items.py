"""Gli oggetti nel GMCP: `Char.Items` (inventario, stanza, contenitori), `Char.Equipment` e `Shop.List`.

Un oggetto, ovunque appaia, ha la stessa forma (i primi tre campi sono quelli dei MUD IRE):
`{id, name, attrib, vnum, type, wear, weight, condition?, flags}`.
`id` e' un numero che vale finche' l'oggetto esiste in memoria (`ids.thing_id`: dopo un riavvio si riassegna); `name` e' nella lingua del giocatore;
`attrib` e' una stringa di lettere IRE: `w` indossato, `W` si puo' indossare, `c` contenitore, `f` liquido, `e` commestibile, `t` si puo' prendere,
`d` cadavere; in `room` ci sono anche i mostri (`mob_payload`, `attrib` `m`);
`type` e `wear` (gli slot dove si indossa) sono id neutri; `condition` (0-100) c'e' solo per armi e armature; `flags` sono i marcatori che il
giocatore vede (`invisible`, `evil`, `magic`, `reforged`, `glow`, `hum`)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.character import equipment
from pachimud.character.light import can_see_obj
from pachimud.character.look import object_mark_ids
from pachimud.common.helpers.local_text import text_for
from pachimud.fight.combat import has_flag
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.zone.room.room import can_see

from .ids import thing_id
from .keyed import LISTS, Rows, send_list

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object
    from pachimud.server.player import Player

def wear_slots(item: Object) -> list[str]:
    """Gli slot dove si puo' indossare `item`, nell'ordine di `equipment`; vuoto se non si indossa."""
    slots = {pos for flag in equipment.flags(item) for pos in equipment.SLOTS.get(flag, ())}
    if item.proto.object_type == "LIGHT":
        slots.add(P.LIGHT)
    return [pos.name.lower() for pos in equipment.SHOW_ORDER if pos in slots]


def attrib(item: Object, worn: bool, wearable: bool) -> str:
    """Le lettere IRE di `item`: `w` indossato, `W` indossabile (`wearable`: ha degli slot), `c` contenitore, `f` liquido, `e` commestibile,
    `t` prendibile, `d` cadavere."""
    kind = item.proto.object_type
    letters = [("w", worn), ("W", wearable), ("c", item.is_container), ("f", item.is_drinkcon), ("e", kind == "FOOD"), ("t", item.can_take),
               ("d", item.is_corpse)]
    return "".join(letter for letter, on in letters if on)


def condition(item: Object) -> int | None:
    """Integrita' da 0 a 100 di un'armatura (CA rimasta) o di un'arma (facce del dado rimaste); `None` per gli altri oggetti."""
    kind = item.proto.object_type
    if kind == "ARMOR" and (best := getattr(item.proto, "armor_class", 0)) > 0:
        return max(0, min(100, 100 * item.armor_class // best))
    if kind == "WEAPON" and (sides := getattr(item.proto, "die_size", 0)) > 0:
        return max(0, 100 - 100 * item.state.get("wear", 0) // sides)
    return None


def item_payload(viewer: Creature, item: Object, worn: bool = False) -> dict[str, Any]:
    """`item` com'e' per `viewer`."""
    slots = wear_slots(item)
    data: dict[str, Any] = {
        "id": thing_id(item), "name": text_for(viewer, item.short_description), "attrib": attrib(item, worn, bool(slots)), "vnum": item.vnum,
        "type": item.proto.object_type.lower(), "wear": slots, "weight": item.weight, "flags": object_mark_ids(viewer, item),
    }
    if (integrity := condition(item)) is not None:
        data["condition"] = integrity
    return data


def _rows(viewer: Creature, items: list[Object], *, worn: bool = False, visible: bool = True) -> Rows:
    """Le righe di `items` per `viewer`, per `id`; con `visible` solo quelle che vede."""
    return {thing_id(i): item_payload(viewer, i, worn) for i in items if not visible or can_see_obj(viewer, i)}


def inventory(viewer: Creature) -> Rows:
    """`Char.Items` `inv`: cio' che `viewer` porta (non cio' che indossa: sta in `Char.Equipment`)."""
    return _rows(viewer, viewer.inventory, visible=False)


def mob_payload(viewer: Creature, mob: Creature) -> dict[str, Any]:
    """Un mostro nella stanza, nella forma degli oggetti: `attrib` `m`, `vnum`, `fighting` (sta combattendo) e `flags` (`aggressive`,
    `shopkeeper`)."""
    flags = [name for name, on in (("aggressive", has_flag(mob, "AGGRESSIVE")), ("shopkeeper", getattr(mob, "shop", None) is not None)) if on]
    return {"id": thing_id(mob), "name": getattr(mob, "short_description", "") or mob.name, "attrib": "m", "vnum": getattr(mob, "vnum", 0),
            "fighting": mob.fighting is not None, "flags": flags}


def room_items(viewer: Creature) -> Rows:
    """`Char.Items` `room`: gli oggetti a terra che `viewer` vede e i mostri che vede (non una cavalcatura con qualcuno in sella: sta con chi la cavalca)."""
    if viewer.room.is_void:
        return {}
    mobs = [m for m in viewer.room.characters_present if m.is_mob and m.ridden_by is None and can_see(viewer, m)]
    return {**_rows(viewer, viewer.room.objects_present), **{thing_id(m): mob_payload(viewer, m) for m in mobs}}


def equipment_rows(player: Player) -> Rows:
    """`Char.Equipment`: una riga per ogni slot (`item` e' `null` se e' vuoto), nell'ordine di `equipment`."""
    worn = player.character.equipped
    rows: Rows = {}
    for pos in equipment.SHOW_ORDER:
        slot = pos.name.lower()
        rows[slot] = {"slot": slot, "name": player.t(f"gmcp.slot.{slot}"),
                      "item": item_payload(player.character, worn[pos], worn=True) if pos in worn else None}
    return rows


def _everything(viewer: Creature) -> list[Object]:
    """Tutti gli oggetti che `viewer` puo' avere davanti: portati, indossati e a terra, con quello che contengono."""
    found: list[Object] = []
    stack = [*viewer.inventory, *viewer.equipped.values(), *([] if viewer.room.is_void else viewer.room.objects_present)]
    while stack:
        item = stack.pop()
        found.append(item)
        stack.extend(item.contents)
    return found


def find(viewer: Creature, wanted: int) -> Object | None:
    """L'oggetto di `viewer` con quell'`id` (portato, indossato, a terra o dentro un contenitore), `None` se non c'e'."""
    return next((i for i in _everything(viewer) if thing_id(i) == wanted), None)


def contents(viewer: Creature, container: Object) -> Rows:
    """`Char.Items` `rep<id>`: il contenuto di un contenitore aperto (come `look in`); niente se e' chiuso o non e' un contenitore."""
    return {} if not container.is_container or container.is_closed else _rows(viewer, container.contents, visible=False)


def send_inventory(player: Player, force: bool = False) -> None:
    """`Char.Items` `inv`: la lista o la differenza dall'ultima volta."""
    send_list(player, "Char.Items", inventory(player.character), key="Char.Items:inv", head={"location": "inv"}, force=force)


def send_room(player: Player, force: bool = False) -> None:
    """`Char.Items` `room`: la lista o la differenza dall'ultima volta."""
    send_list(player, "Char.Items", room_items(player.character), key="Char.Items:room", head={"location": "room"}, force=force)


def send_contents(player: Player, wanted: int) -> None:
    """`Char.Items.Contents <id>`: la lista del contenitore (`location` e' `rep<id>`); non si aggiorna da sola, si richiede di nuovo."""
    if (box := find(player.character, wanted)) is not None and box.is_container and not box.is_closed:
        location = f"rep{wanted}"
        send_list(player, "Char.Items", contents(player.character, box), key=f"Char.Items:{location}", head={"location": location}, force=True)


def send_equipment(player: Player, force: bool = False) -> None:
    """`Char.Equipment`: tutti gli slot, poi solo quelli cambiati (`Update {slot, name, item}`)."""
    send_list(player, "Char.Equipment", equipment_rows(player), list_field="slots", row_field=None, force=force)


def send_items(player: Player) -> None:
    """`Char.Items`: inventario e stanza."""
    send_inventory(player)
    send_room(player)


LISTS["Char.Items"], LISTS["Char.Equipment"] = send_items, send_equipment


def shop_list(keeper: Creature, viewer: Creature, goods: list[tuple[Object, int]]) -> dict[str, Any]:
    """`Shop.List`: il negoziante e le merci in vendita (`goods`: oggetto e prezzo in monete); gli oggetti hanno in piu' `price`."""
    return {"keeper": {"name": keeper.name}, "items": [{**item_payload(viewer, item), "price": price} for item, price in goods]}
