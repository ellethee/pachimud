"""Le missioni degli assegnatari (manuale 9.5): regole su `Character.missions`.

Stato: `{"points": n, "done": n, "done_mob": n, "done_object": n, "failed": n, "refused": n, "last_done": ts, "active": {...} | None}`; la missione
in corso ha `giver` (vnum del mob), `kind` (`mob`|`object`), `target` (vnum), `started`, `deadline`, `killed`, `group` (quanti erano nel gruppo alla
morte del bersaglio) e `helpers` (nomi dei compagni presenti). Tempi in secondi reali (`now`); i numeri (premi, tempi, penalita') sono dei
`mission_givers` del YAML. I messaggi sono in `commands.quest.mission.*`."""

from __future__ import annotations

import random
import time
from typing import TYPE_CHECKING, Any, cast

from .registry import get_book
from .schema import LoaderMissionGiver
from pachimud import objectives
from pachimud.character.character import Character
from pachimud.character.saving import max_level

if TYPE_CHECKING:
    from pachimud.character.character import Character

MAX_POINTS = 20_000
"""Il massimo di punti missione accumulabili (manuale 9.5)."""
GROUP = "quest"
P = f"commands.{GROUP}.mission"


def now() -> float:
    """L'ora reale in secondi (i test la sostituiscono)."""
    return time.time()


def _m(ch: "Character") -> dict[str, Any]:
    """Lo stato delle missioni del personaggio, con i contatori che servono."""
    m = ch.missions
    for key in ("points", "done", "done_mob", "done_object", "failed", "refused"):
        m.setdefault(key, 0)
    m.setdefault("last_done", 0)
    m.setdefault("active", None)
    return m


def active(ch: "Character") -> dict[str, Any] | None:
    """La missione in corso, se c'e'."""
    return _m(ch)["active"]


def points(ch: "Character") -> int:
    """I punti missione."""
    return _m(ch)["points"]


def giver_here(ch: "Character") -> tuple[Any, LoaderMissionGiver] | None:
    """Il primo mob assegnatario nella stanza di `ch` con la sua configurazione."""
    givers = get_book(ch.srv).givers
    mobs: list[Any] = [m for m in ch.room.characters_present if m.is_mob]
    return next(((m, givers[m.vnum]) for m in mobs if m.vnum in givers), None)


def minutes(seconds: float) -> int:
    """Minuti interi (per eccesso) di un intervallo."""
    return max(0, int(-(-seconds // 60)))


def cooldown_left(ch: "Character", giver: LoaderMissionGiver) -> int:
    """Secondi che mancano prima di poter chiedere un'altra missione dopo una riuscita."""
    return max(0, int(_m(ch)["last_done"] + giver.cooldown_minutes * 60 - now()))


def _name(ch: "Character", kind: str, vnum: int) -> str:
    """Il nome breve del mob o dell'oggetto bersaglio (il vnum se il prototipo non e' caricato)."""
    srv = cast(Any, ch.srv)
    protos = getattr(srv.mob_manager, "mobs_protos", {}) if kind == "mob" else getattr(srv.object_manager, "objects_protos", {})
    proto = protos.get(vnum)
    return getattr(proto, "short_description", None) or f"#{vnum}"


def describe(ch: "Character", mission: dict[str, Any]) -> tuple[str, str]:
    """Il testo di `missione info`: (la riga della missione, la riga di aiuto sulla zona o vuota)."""
    name = _name(ch, mission["kind"], mission["target"])
    zone = mission.get("zone", "")
    return ch.t(f"{P}.info.{mission['kind']}", target=name), (ch.t(f"{P}.info.zone", target=name, zone=zone) if zone else "")


def _candidates(ch: "Character", giver: LoaderMissionGiver) -> list[tuple[str, int, str]]:
    """I bersagli possibili adesso: `(tipo, vnum, zona)` per i mob con un esemplare vivo nel mondo e gli oggetti che esistono nel mondo."""
    srv = cast(Any, ch.srv)
    out: list[tuple[str, int, str]] = []
    alive = {}
    for mob in srv.mob_manager.mobs.values():
        flags = {f.upper().replace("-", "_") for f in mob.flags}  # `NO_QUEST_TARGET`: mai bersaglio di una missione
        if mob.vnum in giver.mob_targets and "NO_QUEST_TARGET" not in flags and not mob.is_dead and mob.room is not None and not mob.room.is_void:
            alive.setdefault(mob.vnum, getattr(mob.room.zone, "name", "") or "")
    out += [("mob", v, z) for v, z in alive.items()]
    existing = {o.vnum for o in srv.zone_manager._objects_in_world()}
    out += [("object", v, "") for v in giver.object_targets if v in existing]
    return out


def spawn_generated(ch: "Character", giver: LoaderMissionGiver) -> tuple[int, str] | None:
    """Genera il mob della missione di un Adepto: livello di `ch` (piu' `level_per_member` per ogni compagno di gruppo oltre il primo) e punti
    ferita del prototipo aumentati di `hp_percent_per_member` % per compagno. Ritorna `(vnum, nome della zona)`, o `None` se non si puo'."""
    from pachimud.fight.combat import group_members  # in funzione: rompe un ciclo di import

    spec = giver.generated
    srv = cast(Any, ch.srv)
    if spec is None or max_level(ch) < spec.min_level:
        return None
    mob = srv.mob_manager.get_new_instance(spec.mob)
    if mob is None:
        return None
    extra = max(0, len(group_members(ch)) - 1) if ch.grouped else 0
    mob.level = min(70, max_level(ch) + spec.level_per_member * extra)
    mob.hit_points_max = mob.hit_points_max * (100 + spec.hp_percent_per_member * extra) // 100
    mob.hit_points_current = mob.hit_points_max
    mob.ext["mission_owner"] = ch.name
    room = srv.room(random.choice(spec.rooms))
    room.enter(mob)
    return spec.mob, getattr(room.zone, "name", "") or ""


def despawn_generated(ch: "Character") -> None:
    """Toglie dal gioco il mob generato per `ch` se e' ancora vivo (la missione e' finita, scaduta o rifiutata)."""
    from pachimud.mob.extract import extract_mob  # in funzione: rompe un ciclo di import

    for mob in [m for m in list(cast(Any, ch.srv).mob_manager.mobs.values()) if m.ext.get("mission_owner") == ch.name and not m.is_dead]:
        extract_mob(mob)


def ask(ch: "Character", giver_mob: Any, giver: LoaderMissionGiver) -> str:
    """`missione chiedo`: assegna una missione di un tipo e con un bersaglio a caso fra quelli possibili; ritorna la chiave dell'esito
    (`asked` se e' riuscito, altrimenti il motivo: `level`, `active`, `cooldown`, `nothing`)."""
    m = _m(ch)
    if ch.level < giver.min_level:
        return "level"
    if m["active"]:
        return "active"
    if cooldown_left(ch, giver):
        return "cooldown"
    pool = _candidates(ch, giver)
    if giver.generated and max_level(ch) >= giver.generated.min_level:
        pool.append(("generated", giver.generated.mob, ""))  # un Adepto puo' avere anche un mob generato su misura
    if not pool:
        return "nothing"
    kind = random.choice(sorted({k for k, _, _ in pool}))  # prima il tipo, poi il bersaglio: due tipi hanno la stessa probabilita'
    _, target, zone = random.choice([c for c in pool if c[0] == kind])
    generated = kind == "generated"
    if generated:
        spawned = spawn_generated(ch, giver)
        if spawned is None:
            return "nothing"
        kind, (target, zone) = "mob", spawned
    start = now()
    m["active"] = {"giver": giver_mob.vnum, "kind": kind, "target": target, "started": start, "deadline": start + giver.time_limit_minutes * 60,
                   "killed": False, "group": 1, "helpers": [], "zone": zone, "generated": generated}
    ch.dirty = True
    return "asked"


def lose_points(ch: "Character", amount: int) -> int:
    """Toglie fino a `amount` punti (mai sotto zero); ritorna quanti ne ha tolti."""
    m = _m(ch)
    lost = min(amount, m["points"])
    m["points"] -= lost
    return lost


def expire(ch: "Character") -> bool:
    """Se il tempo della missione in corso e' finito la chiude: penalita' in punti (quella dell'assegnatario), un fallimento in piu'."""
    if not isinstance(getattr(ch, "missions", None), dict):  # una creatura senza stato di missioni (non un giocatore)
        return False
    m = _m(ch)
    mission = m["active"]
    if not mission or now() <= mission["deadline"]:
        return False
    giver = get_book(ch.srv).givers.get(mission["giver"])
    lost = lose_points(ch, giver.penalty_points if giver else 0)
    despawn_generated(ch)
    m["active"] = None
    m["failed"] += 1
    ch.dirty = True
    ch.message(ch.t(f"{P}.expired", points=lost))
    return True


def refuse(ch: "Character") -> int | None:
    """`missione rifiuto`: perde il doppio della penalita' e puo' subito chiederne un'altra (azzera la pausa); `None` se non ha missioni."""
    m = _m(ch)
    mission = m["active"]
    if not mission:
        return None
    giver = get_book(ch.srv).givers.get(mission["giver"])
    lost = lose_points(ch, 2 * giver.penalty_points if giver else 0)
    despawn_generated(ch)
    m["active"] = None
    m["refused"] += 1
    m["last_done"] = 0
    ch.dirty = True
    return lost


def is_done(ch: "Character", mission: dict[str, Any]) -> bool:
    """Il bersaglio e' stato ucciso (tipo mob) oppure ce l'ha addosso (tipo oggetto: non si consegna al mob)."""
    if mission["kind"] == "mob":
        return bool(mission["killed"])
    return any(o.vnum == mission["target"] for o in (*ch.inventory, *ch.equipped.values()))


def _online(ch: "Character", names: list[str]) -> list["Character"]:
    """I personaggi connessi con quei nomi (gli assenti non ricevono nulla)."""
    pcs = getattr(ch.srv, "pcs", {})
    wanted = {n.lower() for n in names}
    return [p.character for p in pcs.values() if getattr(p, "character", None) is not None and p.character.name.lower() in wanted]


def _grant(who: "Character", pts: int, gold: int) -> None:
    """Punti (fino al massimo) e monete a un personaggio, con i messaggi."""
    m = _m(who)
    m["points"] = min(MAX_POINTS, m["points"] + pts)
    who.gold += gold
    who.dirty = True
    who.message(who.t(f"{P}.reward", points=pts, gold=gold))


def complete(ch: "Character", giver: LoaderMissionGiver) -> bool:
    """`missione completa`: se la missione e' fatta da' i punti e le monete (divisi in parti uguali fra chi era nel gruppo alla morte del
    bersaglio, aiutanti connessi compresi) e aggiorna le statistiche di chi l'aveva in carico; `False` se non e' fatta."""
    m = _m(ch)
    mission = m["active"]
    if not mission or not is_done(ch, mission):
        return False
    share = max(1, mission["group"]) if mission["kind"] == "mob" else 1
    pts = random.randint(giver.points_min, giver.points_max) // share
    gold = random.randint(giver.gold_min, giver.gold_max) // share
    despawn_generated(ch)
    m["active"] = None
    m["done"] += 1
    m["done_" + mission["kind"]] += 1
    m["last_done"] = now()

    objectives.add(ch, "missions")  # BRACCIO DESTRO
    for who in [ch, *_online(ch, mission["helpers"])]:
        _grant(who, pts, gold)
    return True


def on_kill(killer: Any, victim: Any) -> None:
    """Un mob e' stato ucciso: chi ha in carico la sua uccisione (il killer o un compagno di gruppo presente in stanza) la mette a segno, e
    si ricorda quanti erano e chi (per dividere il premio al completamento)."""
    from pachimud.fight.combat import group_members  # in funzione: rompe un ciclo di import

    vnum = getattr(victim, "vnum", None)
    if vnum is None:
        return
    members = group_members(killer) if killer.grouped else []
    present: list[Any] = list({id(m): m for m in (killer, *members)}.values())
    for who in present:
        mission = who.missions.get("active") if isinstance(who, Character) else None
        if (mission and mission["kind"] == "mob" and mission["target"] == vnum and not mission["killed"] and now() <= mission["deadline"]
                and (not mission.get("generated") or victim.ext.get("mission_owner") == who.name)):
            mission["killed"] = True
            mission["group"] = len(present)
            mission["helpers"] = [m.name for m in present if isinstance(m, Character) and m is not who]
            who.dirty = True
            who.message(who.t(f"{P}.killed"))


def buy(ch: "Character", giver: LoaderMissionGiver, reward_id: str) -> str:
    """`missione compro <premio>`: spende i punti e mette l'oggetto in inventario; ritorna `bought` o il motivo (`unknown`, `points`)."""
    from pachimud.character.character import cap_counter  # in funzione: come `Character` sopra, solo per i tipi
    from pachimud.character import ext_state

    reward = next((r for r in giver.rewards if r.id.lower() == reward_id.lower()), None)
    if reward is None:
        return "unknown"
    if points(ch) < reward.price:
        return "points"
    try:
        runes = ext_state.ext_of(ch, "runes") if reward.runes else None
    except KeyError:  # l'estensione `runes` non e' accesa
        runes = None
    if reward.runes and runes is None:
        return "no_runes"  # senza l'estensione `runes` il premio non esiste
    item = None
    if reward.object is not None:
        try:
            item = cast(Any, ch.srv).object_manager.get_new_instance(reward.object)
        except ValueError:
            return "unknown"
    _m(ch)["points"] -= reward.price
    if item is not None:
        if reward.personal:
            item.state["owner"] = ch.name.lower()
        ch.inventory.append(item)
        ch.message(ch.t(f"{P}.bought", object=item.short_description, price=reward.price))
    if runes is not None:
        runes.runes = cap_counter(runes.runes + reward.runes, "runes", ch.name)
        ch.message(ch.t(f"{P}.bought_runes", runes=reward.runes, price=reward.price))
    ch.dirty = True
    return "bought"
