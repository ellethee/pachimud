"""Le cavalcature personali (manuale 9.4.3-9.4.9): acquisto dallo stalliere, box, richiamo, nome, colore, statistiche, sacrificio e morte.

Lo stato sta in `Character.personal_mounts` (`{"owned": [record], "active": indice | None}`, colonna JSON); il mob in circolazione e'
`Character.active_mount` (solo in memoria): un seguace del giocatore, che lo monta e gli da' ordini come a ogni cavalcatura.
Una cavalcatura in affitto e' lo stesso mob, senza record (`Mob.rent_price` > 0)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from pachimud.mob.extract import extract_mob
from pachimud.weather.events import subscribe

from .schema import MAX_OWNED, HarnessItem, StableMount, StableProto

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
FLEE_PERCENT = 25
"""Sotto questa percentuale di punti ferita, in combattimento, la cavalcatura fugge alla stalla."""
FOOD = "MOUNT_FOOD"
"""Il nome dell'effetto temporaneo del cibo (e il tipo dell'oggetto)."""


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
    from pachimud import objectives  # in funzione: rompe un ciclo di import

    ch.gold -= price
    objectives.add(ch, "mounts_bought")  # STALLIERE
    objectives.once(ch, "mount_kinds", str(item.mob))  # GESTORE DI MANEGGIO
    if dead is not None:
        dead.update(dead=False, hp=None, mv=None, parked=None)
        return "rebought"
    records.append({"mob": item.mob, "name": "", "color": COLORS[0], "dead": False, "hp": None, "mv": None, "parked": None})
    return "bought"


def stable_of(vnum: int, srv: Any) -> tuple[StableProto, StableMount] | None:
    """Lo stalliere che vende il mob `vnum`, con la voce di listino (il primo, se piu' d'uno)."""
    for proto in srv.mob_manager.mobs_protos.values():
        if (stable := getattr(proto, "stable", None)) is None:
            continue
        for item in stable.mounts:
            if item.mob == vnum:
                return stable, item
    return None


def apply_bonuses(mob: Mob, record: dict[str, Any]) -> None:
    """Da' al mob i bonus permanenti di finimenti e rune (rifatti da capo a ogni chiamata)."""
    from pachimud.skill.effects import apply_affect, revert_affect  # in funzione: rompe un ciclo di import

    gear = [HarnessItem.model_validate(g) for g in record.get("gear", {}).values()]
    hp = sum(g.hp for g in gear) + record.get("rune_hp", 0)
    mv = sum(g.mv for g in gear) + record.get("rune_mv", 0)
    if "HARNESS" in mob.affects:
        revert_affect(mob, "HARNESS")
    apply_affect(mob, "HARNESS", PERMANENT, {"hit_points_max": hp, "move_max": mv, "ac": -sum(g.armor for g in gear)})
    mob.ride_bonus = sum(g.ride for g in gear)
    mob.carry_bonus = sum(g.carry for g in gear)


def food_mods(affects: dict[str, int]) -> dict[str, int]:
    """Gli `affects` di un cibo (`HIT`, `MOVE`, `STR`..., `AC`, `HITROLL`, `DAMROLL`) come modificatori di un effetto."""
    from pachimud.character.equipment import STAT_APPLY  # in funzione: rompe un ciclo di import

    mods: dict[str, int] = {}
    for raw, value in affects.items():
        key = raw.removeprefix("APPLY_")
        stat = STAT_APPLY.get(key) or (key.lower() if key in ("AC", "HITROLL", "DAMROLL") else None)
        if stat:
            mods[stat] = mods.get(stat, 0) + value
    return mods


def feed(mob: Mob, mods: dict[str, int], hours: int) -> None:
    """Il cibo: `mods` per `hours` ore di gioco; il nuovo sostituisce il vecchio."""
    from pachimud.skill.effects import apply_affect  # in funzione: rompe un ciclo di import

    apply_affect(mob, FOOD, hours, mods)


def _spawn(ch: Character, vnum: int) -> Mob | None:
    """Il mob `vnum` nella stanza di `ch`, affascinato e al suo seguito, come sua cavalcatura attiva."""
    from pachimud.skill.effects import apply_affect  # in funzione: rompe un ciclo di import

    mob = ch.srv.mob_manager.get_new_instance(vnum)  # type: ignore[union-attr]
    if mob is None:
        return None
    mob.mount_owner = ch.name
    mob.room = ch.room
    mob.home_vnum = ch.room.vnum
    mob.follow(ch)
    apply_affect(mob, "CHARM", PERMANENT, {})
    ch.active_mount = mob
    return mob


def summon(ch: Character, index: int) -> Mob | None:
    """Fa arrivare la cavalcatura `index` nella stanza di `ch`: nasce dal prototipo con nome, colore, finimenti, rune e punti
    salvati, e lo segue. `None` se il prototipo non esiste piu'."""
    record = owned(ch)[index]
    mob = _spawn(ch, record["mob"])
    if mob is None:
        return None
    if record["name"]:
        mob.keywords = f"{mob.keywords} {record['name']}"
        mob.name = f"{record['name']}"
    if record["color"] != COLORS[0]:
        mob.long_description = f"{mob.long_description.rstrip()} ({record['color']})"
    apply_bonuses(mob, record)
    if record.get("food"):
        hours, mods = record["food"]
        feed(mob, mods, hours)
    restored = record["parked"] is None or now() - record["parked"] >= RESTORE_SECONDS
    mob.hit_points_current = mob.hit_points_max if restored else min(mob.hit_points_max, record["hp"] or mob.hit_points_max)
    mob.move_current = mob.move_max if restored else min(mob.move_max, record["mv"] or mob.move_max)
    state(ch)["active"] = index
    return mob


def rent(ch: Character, item: StableMount) -> str:
    """Affitta `item`: paga la prima ora e la fa arrivare. Ritorna la chiave dell'esito (`done` o un rifiuto)."""
    if item.rent <= 0:
        return "not_rentable"
    if ch.active_mount is not None:
        return "busy"
    if ch.gold < item.rent:
        return "no_money"
    mob = _spawn(ch, item.mob)
    if mob is None:
        return "gone"
    ch.gold -= item.rent
    mob.rent_price = item.rent
    return "done"


def park(ch: Character) -> bool:
    """Rimanda la cavalcatura attiva al box (quella in affitto torna alla stalla): salva punti ferita, movimento, cibo e l'ora,
    poi la toglie dal gioco. `False` se non ce n'e'."""
    mob, record = ch.active_mount, active_record(ch)
    if mob is None or (record is None and not mob.rent_price):
        return False
    if record is not None:
        food = [mob.affects[FOOD], mob.affect_mods[FOOD]] if FOOD in mob.affects else None
        record.update(hp=mob.hit_points_current, mv=mob.move_current, parked=now(), food=food)
    if mob.ridden_by is not None:
        from pachimud.character.riding import fall_off  # in funzione: rompe un ciclo di import

        fall_off(mob.ridden_by, mob)
    ch.active_mount = None  # prima di `extract_mob`: `detach` rientrerebbe qui
    state(ch)["active"] = None
    extract_mob(mob)
    return True


def sacrifice(ch: Character, index: int) -> None:
    """Sacrifica la cavalcatura `index` (per sempre, con nome, colore e potenziamenti); se era quella in circolazione sparisce."""
    if state(ch)["active"] == index:
        park(ch)
    owned(ch).pop(index)
    if (idx := state(ch)["active"]) is not None and idx > index:
        state(ch)["active"] = idx - 1


def _players(srv: Any) -> list[Character]:
    """I personaggi nel mondo: connessi e link dead."""
    found = [getattr(p, "character", None) for p in list(srv.pcs.values())]
    found += [c for c, _ in getattr(srv, "linkdead", {}).values()]
    return [c for c in found if c is not None]


def _owner(mob: Mob, srv: Any) -> Character | None:
    """Il padrone (in gioco) di cui `mob` e' la cavalcatura attiva."""
    return next((c for c in _players(srv) if c.name == mob.mount_owner and getattr(c, "active_mount", None) is mob), None)


def on_death(mob: Mob, srv: Any) -> None:
    """Una cavalcatura personale e' morta: se assicurata torna alla stalla con i finimenti (l'assicurazione si consuma), altrimenti
    il padrone la ritrova come «morta» nell'elenco, senza finimenti ne' cibo, da riacquistare."""
    ch = _owner(mob, srv)
    if ch is None:
        return
    record = active_record(ch)
    ch.active_mount = None
    state(ch)["active"] = None
    if record is None:
        ch.message(ch.t(f"{P}.rent_died", name=mob.short_description))
        return
    insured = record.pop("insured", False)
    record.update(dead=not insured, hp=None, mv=None, parked=None, food=None)
    if not insured:
        record.pop("gear", None)
    ch.message(ch.t(f"{P}.{'insured_died' if insured else 'died'}", name=mob.short_description))


def on_second(srv: Any) -> None:
    """Una cavalcatura che combatte sotto il 25% dei punti ferita fugge alla stalla."""
    for ch in _players(srv):
        mob = getattr(ch, "active_mount", None)
        if (mob is not None and mob.fighting is not None and not mob.is_dead
                and mob.hit_points_current * 100 < mob.hit_points_max * FLEE_PERCENT):
            ch.message(ch.t(f"{P}.fled", name=mob.short_description))
            park(ch)


def on_hour(srv: Any) -> None:
    """Un'ora di gioco: si paga l'affitto; finiti i soldi la cavalcatura torna alla stalla."""
    for ch in _players(srv):
        mob = getattr(ch, "active_mount", None)
        if mob is None or not mob.rent_price:
            continue
        if ch.gold < mob.rent_price:
            ch.message(ch.t(f"{P}.rent_over", name=mob.short_description))
            park(ch)
        else:
            ch.gold -= mob.rent_price


subscribe("second", on_second)
subscribe("hour", on_hour)


def display_name(ch: Character, record: dict[str, Any]) -> str:
    """Il nome di una cavalcatura nell'elenco: il nome scelto (se c'e') e quello del prototipo."""
    proto = ch.srv.mob_manager.mobs_protos.get(record["mob"])  # type: ignore[union-attr]
    base = proto.short_description if proto else str(record["mob"])
    return f"{record['name']} ({base})" if record["name"] else base
