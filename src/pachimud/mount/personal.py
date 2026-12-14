"""Le cavalcature personali (manuale 9.4.3-9.4.9): acquisto dallo stalliere, box, richiamo, nome, colore, statistiche, sacrificio e morte.

Lo stato sta in `Character.personal_mounts` (`{"owned": [record], "active": indice | None}`, colonna JSON); il mob in circolazione e'
`Character.active_mount` (solo in memoria): un seguace del giocatore, che lo monta e gli da' ordini come a ogni cavalcatura."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from pachimud.mob.extract import extract_mob

from .schema import MAX_OWNED, StableMount, StableProto

if TYPE_CHECKING:
    from pachimud.character.character import Character
    from pachimud.mob.mob import Mob

P = "mounts"
COLORS = ("marrone", "nero", "bianco", "grigio", "baio")
"""I colori scelti con `cavalcatura colore` (il manuale non ne da' l'elenco; alla consegna il manto e' marrone, il primo)."""
RESTORE_SECONDS = 30 * 60
"""Dopo tanti secondi reali dal congedo la cavalcatura torna con punti ferita e movimento al massimo (manuale 9.4.9.2)."""
PERMANENT = 1_000_000
"""Durata (tick) del fascino di una cavalcatura personale: di fatto non scade."""


def now() -> float:
    """L'ora reale in secondi (una funzione a parte, i test la sostituiscono)."""
    return time.time()


def state(ch: Character) -> dict[str, Any]:
    """Lo stato delle cavalcature di `ch` (creato al primo uso)."""
    data = ch.personal_mounts
    data.setdefault("owned", [])
    data.setdefault("active", None)
    return data


def owned(ch: Character) -> list[dict[str, Any]]:
    """I record delle cavalcature acquistate."""
    return state(ch)["owned"]


def active_record(ch: Character) -> dict[str, Any] | None:
    """Il record della cavalcatura in circolazione, se c'e'."""
    idx = state(ch)["active"]
    return owned(ch)[idx] if idx is not None and idx < len(owned(ch)) else None


def refusal(ch: Character, stable: StableProto) -> str | None:
    """La chiave del rifiuto se `ch` non puo' gestire cavalcature personali (Cavalcare non abbastanza, quest non fatta), o `None`."""
    if ch.skill_percentages.get("ride", 0) < stable.min_ride:
        return "need_ride"
    if stable.quest and stable.quest not in ch.quests.get("done", {}):
        return "need_quest"
    return None


def find_mount(stable: StableProto, word: str, srv: Any) -> StableMount | None:
    """La cavalcatura in vendita le cui parole chiave (o il vnum) corrispondono a `word`."""
    for item in stable.mounts:
        proto = srv.mob_manager.mobs_protos.get(item.mob)
        if str(item.mob) == word or (proto and any(k.startswith(word.lower()) for k in proto.keywords.lower().split())):
            return item
    return None


def buy(ch: Character, stable: StableProto, item: StableMount) -> str:
    """Compra `item`: ritorna la chiave dell'esito (`bought`, `rebought` per una morta riacquistata a meta' prezzo, o un rifiuto)."""
    if (why := refusal(ch, stable)) is not None:
        return why
    records = owned(ch)
    dead = next((r for r in records if r["mob"] == item.mob and r["dead"]), None)
    if dead is None and any(r["mob"] == item.mob for r in records):
        return "already"
    if dead is None and len(records) >= MAX_OWNED:
        return "too_many"
    price = item.price // 2 if dead else item.price
    if ch.gold < price:
        return "no_money"
    ch.gold -= price
    if dead is not None:
        dead.update(dead=False, hp=None, mv=None, parked=None)
        return "rebought"
    records.append({"mob": item.mob, "name": "", "color": COLORS[0], "dead": False, "hp": None, "mv": None, "parked": None})
    return "bought"


def summon(ch: Character, index: int) -> Mob | None:
    """Fa arrivare la cavalcatura `index` nella stanza di `ch`: nasce dal prototipo con nome, colore e punti salvati, e lo segue.
    `None` se il prototipo non esiste piu'."""
    from pachimud.skill.effects import apply_affect  # in funzione: rompe un ciclo di import

    srv = ch.srv
    record = owned(ch)[index]
    mob = srv.mob_manager.get_new_instance(record["mob"])  # type: ignore[union-attr]
    if mob is None:
        return None
    mob.mount_owner = ch.name
    if record["name"]:
        mob.keywords = f"{mob.keywords} {record['name']}"
        mob.name = f"{record['name']}"
    if record["color"] != COLORS[0]:
        mob.long_description = f"{mob.long_description.rstrip()} ({record['color']})"
    restored = record["parked"] is None or now() - record["parked"] >= RESTORE_SECONDS
    if not restored:
        mob.hit_points_current = min(mob.hit_points_max, record["hp"] or mob.hit_points_max)
        mob.move_current = min(mob.move_max, record["mv"] or mob.move_max)
    mob.room = ch.room
    mob.home_vnum = ch.room.vnum
    mob.follow(ch)
    apply_affect(mob, "CHARM", PERMANENT, {})
    ch.active_mount = mob
    state(ch)["active"] = index
    return mob


def park(ch: Character) -> bool:
    """Rimanda la cavalcatura attiva al box: salva punti ferita e movimento e l'ora, poi la toglie dal gioco. `False` se non ce n'e'."""
    mob, record = ch.active_mount, active_record(ch)
    if mob is None or record is None:
        return False
    record.update(hp=mob.hit_points_current, mv=mob.move_current, parked=now())
    if mob.ridden_by is not None:
        from pachimud.character.riding import fall_off  # in funzione: rompe un ciclo di import

        fall_off(mob.ridden_by, mob)
    extract_mob(mob)
    ch.active_mount = None
    state(ch)["active"] = None
    return True


def sacrifice(ch: Character, index: int) -> None:
    """Sacrifica la cavalcatura `index` (per sempre, con nome, colore e potenziamenti); se era quella in circolazione sparisce."""
    if state(ch)["active"] == index:
        park(ch)
    owned(ch).pop(index)
    if (idx := state(ch)["active"]) is not None and idx > index:
        state(ch)["active"] = idx - 1


def on_death(mob: Mob, srv: Any) -> None:
    """Una cavalcatura personale e' morta: il suo proprietario (se e' in gioco) la ritrova come «morta» nell'elenco, da riacquistare."""
    for player in list(srv.pcs.values()):
        ch = getattr(player, "character", None)
        if ch is not None and ch.name == mob.mount_owner and getattr(ch, "active_mount", None) is mob:
            if (record := active_record(ch)) is not None:
                record["dead"] = True
            ch.active_mount = None
            state(ch)["active"] = None
            ch.message(ch.t(f"{P}.died", name=mob.short_description))


def display_name(ch: Character, record: dict[str, Any]) -> str:
    """Il nome di una cavalcatura nell'elenco: il nome scelto (se c'e') e quello del prototipo."""
    proto = ch.srv.mob_manager.mobs_protos.get(record["mob"])  # type: ignore[union-attr]
    base = proto.short_description if proto else str(record["mob"])
    return f"{record['name']} ({base})" if record["name"] else base
