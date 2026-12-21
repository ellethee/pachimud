"""Gli oggetti nel GMCP: `Char.Items` (inventario, stanza, contenitori), `Char.Equipment` e `Shop.List`.

Un oggetto, ovunque appaia, ha la stessa forma (i primi tre campi sono quelli dei MUD IRE):
`{id, name, attrib, vnum, type, wear, weight, condition?, flags}`.
`id` e' un numero che vale finche' l'oggetto esiste in memoria (dopo un riavvio si riassegna); `name` e' nella lingua del giocatore;
`attrib` e' una stringa di lettere IRE: `w` indossato, `W` si puo' indossare, `c` contenitore, `f` liquido, `e` commestibile, `t` si puo' prendere;
`type` e `wear` (gli slot dove si indossa) sono id neutri; `condition` (0-100) c'e' solo per armi e armature; `flags` sono i marcatori che il
giocatore vede (`invisible`, `evil`, `magic`, `reforged`, `glow`, `hum`)."""

from __future__ import annotations

from itertools import count
from typing import TYPE_CHECKING, Any, Callable
from weakref import WeakKeyDictionary

from pachimud.character import equipment
from pachimud.character.light import can_see_obj
from pachimud.character.look import object_mark_ids
from pachimud.common.helpers.local_text import text_for
from pachimud.object.enums import ObjectWearPosition as P

from .keyed import Rows, send_list

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object
    from pachimud.server.player import Player

_IDS: WeakKeyDictionary[Object, int] = WeakKeyDictionary()
_NEXT_ID = count(1)


def item_id(item: Object) -> int:
    """Il numero con cui il client riconosce `item`: lo assegna la prima volta che lo si mostra. Non e' `instance_id`, che per gli oggetti
    creati dal gioco (denaro, cadaveri, resti) e' sempre 0."""
    if (known := _IDS.get(item)) is None:
        known = _IDS[item] = next(_NEXT_ID)
    return known


def wear_slots(item: Object) -> list[str]:
    """Gli slot dove si puo' indossare `item`, nell'ordine di `equipment`; vuoto se non si indossa."""
    slots = {pos for flag in equipment.flags(item) for pos in equipment.SLOTS.get(flag, ())}
    if item.proto.object_type == "LIGHT":
        slots.add(P.LIGHT)
    return [pos.name.lower() for pos in equipment.SHOW_ORDER if pos in slots]


def attrib(item: Object, worn: bool, wearable: bool) -> str:
    """Le lettere IRE di `item`: `w` indossato, `W` indossabile (`wearable`: ha degli slot), `c` contenitore, `f` liquido, `e` commestibile,
    `t` prendibile."""
    kind = item.proto.object_type
    letters = [("w", worn), ("W", wearable), ("c", item.is_container), ("f", item.is_drinkcon), ("e", kind == "FOOD"), ("t", item.can_take)]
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
        "id": item_id(item), "name": text_for(viewer, item.short_description), "attrib": attrib(item, worn, bool(slots)), "vnum": item.vnum,
        "type": item.proto.object_type.lower(), "wear": slots, "weight": item.weight, "flags": object_mark_ids(viewer, item),
    }
    if (integrity := condition(item)) is not None:
        data["condition"] = integrity
    return data


def _rows(viewer: Creature, items: list[Object], *, worn: bool = False, visible: bool = True) -> Rows:
    """Le righe di `items` per `viewer`, per `id`; con `visible` solo quelle che vede."""
    return {item_id(i): item_payload(viewer, i, worn) for i in items if not visible or can_see_obj(viewer, i)}


def inventory(viewer: Creature) -> Rows:
    """`Char.Items` `inv`: cio' che `viewer` porta (non cio' che indossa: sta in `Char.Equipment`)."""
    return _rows(viewer, viewer.inventory, visible=False)


def room_items(viewer: Creature) -> Rows:
    """`Char.Items` `room`: gli oggetti a terra che `viewer` vede."""
    return {} if viewer.room.is_void else _rows(viewer, viewer.room.objects_present)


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
    return next((i for i in _everything(viewer) if item_id(i) == wanted), None)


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


SYNCED: dict[str, Callable[[Player], None]] = {"Char.Items": send_items, "Char.Equipment": send_equipment}
"""Le liste del giro periodico: il pacchetto (il client deve aver chiesto la sua `.List`) -> come si manda."""


def sync(player: Player) -> None:
    """Il giro periodico delle liste: a chi le ha chiesto manda le differenze; a chi non le vuole piu' toglie quanto ricordava (se le richiede,
    riparte la lista intera)."""
    for package, send in SYNCED.items():
        if player.wants(f"{package}.List"):
            send(player)
        else:
            for key in [k for k in player.gmcp_sent if k.startswith(package)]:
                del player.gmcp_sent[key]


def shop_list(keeper: Creature, viewer: Creature, goods: list[tuple[Object, int]]) -> dict[str, Any]:
    """`Shop.List`: il negoziante e le merci in vendita (`goods`: oggetto e prezzo in monete); gli oggetti hanno in piu' `price`."""
    return {"keeper": {"name": keeper.name}, "items": [{**item_payload(viewer, item), "price": price} for item, price in goods]}
