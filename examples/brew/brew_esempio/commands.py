"""`brew` (`distilla`): distilla una pozione da una ricetta, consumando gli ingredienti che si portano addosso."""

from __future__ import annotations

from typing import Any

from pachimud.api import command
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.character.saving import max_level
from pachimud.object.object import Object

from brew_esempio.schema import Recipe
from brew_esempio.setup import read_zone

GROUP = "brew"
GROUP_DESCRIPTION = "Pozioni"
P = f"commands.{GROUP}"


def catalog(srv: Any) -> dict[str, Recipe]:
    """Le ricette per id. Le zone si caricano solo quando qualcuno ne visita una stanza: il comando si usa ovunque, quindi la prima volta si
    leggono i file di tutte (senza questo `brew` direbbe «nessuna ricetta» finche' nessuno e' passato dalla zona delle ricette)."""
    manager = srv.zone_manager
    if not manager.rooms.ext.get("brew_scanned"):
        manager.rooms.ext["brew_scanned"] = True
        if not manager.zones:
            manager.load_zones()
        for zone in list(manager.zones.values()):
            read_zone(zone, manager)
    return manager.rooms.ext.setdefault("brew", {})


def pick(inventory: list[Object], wanted: list[int]) -> list[Object] | None:
    """Un oggetto dell'inventario per ogni vnum richiesto (due volte lo stesso vnum = due pezzi); `None` se ne manca uno."""
    free, chosen = list(inventory), []
    for vnum in wanted:
        item = next((o for o in free if o.vnum == vnum), None)
        if item is None:
            return None
        free.remove(item)
        chosen.append(item)
    return chosen


@command("brew", aliases=("distilla",), min_position=Position.STANDING, waits=True)
def brew(character: Creature, *words: str) -> None:
    """Distilla una pozione da una ricetta, consumando gli ingredienti (senza argomenti: l'elenco delle ricette).
    usage: brew [ricetta]
    """
    ch = character
    if not isinstance(ch, Character) or ch.srv is None:
        return
    recipes = catalog(ch.srv)
    if not words:
        ch.tell(*(ch.t(f"{P}.entry", id=r.id, name=r.name, level=r.level, mana=r.mana) for r in recipes.values())) if recipes else ch.message(ch.t(f"{P}.none"))
        return
    if (recipe := recipes.get(words[0].lower())) is None:
        ch.message(ch.t(f"{P}.unknown", id=words[0]))
    elif max_level(ch) < recipe.level:
        ch.message(ch.t(f"{P}.level", level=recipe.level))
    elif ch.mana_current < recipe.mana:
        ch.message(ch.t(f"{P}.mana"))
    elif (used := pick(ch.inventory, recipe.ingredients)) is None:
        ch.message(ch.t(f"{P}.missing", name=recipe.name))
    else:
        from pachimud.fight.combat import set_wait  # in funzione: rompe un ciclo di import

        ch.inventory = [i for i in ch.inventory if not any(i is u for u in used)]  # riassegnato: il dirty tracking non vede le mutazioni
        ch.mana_current -= recipe.mana
        objects = ch.srv.object_manager
        result = Object.from_proto(objects.objects_protos[recipe.result])
        result.instance_id = objects.get_next_instance_id()
        ch.take(result, check=False)  # gli ingredienti pesavano gia': il peso del risultato non puo' bloccare chi li ha usati
        set_wait(ch, recipe.wait)
        ch.message(ch.t(f"{P}.done", object=result.short_description))
