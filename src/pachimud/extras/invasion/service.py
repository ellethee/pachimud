"""Le invasioni di zona: un calendario del giorno reale con fino a 4 invasioni, ognuna una
zona (`invasion*.yaml`) che per un massimo di mezz'ora e' invasa da mob aggressivi; uccidendoli si guadagnano frazioni di scalpo che a
fine invasione diventano scalpi interi, spendibili dal mastro fabbro (`docs/invasioni.md`).

Il calendario del giorno e' estratto con un seme dato dalla data: un riavvio del server lo ritrova uguale. Ogni evento passa da
`pending` a `warned` (preavviso al mondo), `active` (invasori in gioco) e `done`."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from logging import getLogger
from random import Random, choice, randint, sample
from typing import TYPE_CHECKING, Any

from pachimud.config import load_yaml
from pachimud.config.schema.pachimud import InvasionsConfig

from .schema import LoaderInvasion, LoaderInvasionsFile, LoaderReward
from pachimud.character.character import Character, cap_counter
from pachimud.character.preferences import is_on
from pachimud import objectives
from pachimud.command.movement import move
from pachimud.zone.pathfinding import find_path
from pachimud.character.enums import Position
from pachimud.fight.responsible import vanish
from pachimud.fight.responsible import responsible
from pachimud.fight.combat import group_members
from pachimud.character.category import category

if TYPE_CHECKING:
    from pachimud.character.character import Character

log = getLogger(__name__)
P = "invasion"
MAX_SCALPS = 10_000
"""Scalpi accumulabili al massimo da un personaggio."""
KILLER_BONUS = 0.2
"""Quota dell'invasore in piu' per chi da' il colpo di grazia: con 2 personaggi 0.60/0.40 come nell'esempio di riferimento (con 7 viene
0.31/0.11 contro 0.28/0.02: i valori di riferimento sono «puramente indicativi»)."""
SPARED_CATEGORIES = ("newbie", "chump")
"""Novizi e campioni: gli invasori li ignorano (se non attaccano per primi)."""


@dataclass
class Invasion:
    """Un'invasione possibile: il prototipo e la zona che la contiene."""

    proto: LoaderInvasion
    zone: int
    zone_name: str

    @property
    def name(self) -> str:
        """Il nome mostrato."""
        return self.proto.name or self.zone_name


@dataclass
class Event:
    """Un'invasione del calendario di oggi."""

    invasion: str
    start: int
    """Secondo del giorno (locale) in cui inizia."""
    end: int
    phase: str = "pending"
    invaders: list[Any] = field(default_factory=list)
    earned: dict[str, float] = field(default_factory=dict)
    """Frazioni di scalpo guadagnate in questa invasione, per nome del personaggio."""
    in_zone: set[str] = field(default_factory=set)
    """Chi e' gia' stato avvisato di essere in una zona invasa."""


@dataclass
class Registry:
    """Le invasioni e i premi letti dalle zone."""

    invasions: dict[str, Invasion] = field(default_factory=dict)
    rewards: dict[str, LoaderReward] = field(default_factory=dict)


@dataclass
class Day:
    """Il calendario di un giorno."""

    day: date
    events: list[Event]


def load_registry(zones: list[Any]) -> Registry:
    """Le invasioni e i premi dei `invasion*.yaml` nelle zone `zones`; un file errato e' loggato e saltato (lo segnala `validate`)."""
    reg = Registry()
    for zone in zones:
        for file in zone.files("invasion*.yaml"):
            try:
                data = load_yaml(file, LoaderInvasionsFile)
            except Exception:
                log.exception("Invasioni: file %s non letto", file)
                continue
            for proto in data.invasions:
                reg.invasions[proto.id] = Invasion(proto, zone.vnum, zone.name)
            reg.rewards.update({r.id: r for r in data.rewards})
    return reg


def registry(srv: Any) -> Registry:
    """Il registro del server (`srv.invasion_registry`), letto dalle zone la prima volta; `invalidate` lo fa rileggere."""
    reg = getattr(srv, "invasion_registry", None)
    if reg is None:
        manager = getattr(srv, "zone_manager", None)
        if manager is None:
            return Registry()
        if not manager.zones:
            manager.load_zones()
        reg = srv.invasion_registry = load_registry(list(manager.zones.values()))
    return reg


def invalidate(srv: Any) -> None:
    """Fa rileggere le invasioni al prossimo accesso (dopo la ricarica delle zone)."""
    srv.invasion_registry = None


def config(srv: Any) -> InvasionsConfig:
    """La sezione `invasions:` della configurazione (quella di default se il server non ne ha)."""
    return getattr(getattr(srv, "cfg", None), "invasions", None) or InvasionsConfig()


def plan_day(reg: Registry, day: date, per_day: int, warning_minutes: int) -> list[Event]:
    """Il calendario di `day`: da 1 a `per_day` invasioni, ognuna in una fascia della giornata (mai sovrapposte, mai due uguali finche'
    ce ne sono altre), a un orario a caso dopo il preavviso. Stessa data, stesso calendario."""
    if not reg.invasions or per_day <= 0:
        return []
    rng = Random(f"pachimud-invasions-{day.isoformat()}")
    count = rng.randint(1, per_day)
    slot = 86400 // count
    pool = list(reg.invasions.values())
    events: list[Event] = []
    for i in range(count):
        free = [inv for inv in pool if inv.proto.id not in {e.invasion for e in events}] or pool
        inv = rng.choices(free, weights=[x.proto.weight for x in free])[0]
        begin = i * slot + rng.randrange(warning_minutes * 60, slot - 1800)  # slot >= 21600: ci sta sempre
        events.append(Event(inv.proto.id, begin, begin + inv.proto.duration_minutes * 60))
    return events


def today(srv: Any, now: datetime) -> Day:
    """Il calendario di oggi (rifatto al cambio di giorno: prima finisce l'invasione rimasta in corso)."""
    day = getattr(srv, "invasion_day", None)
    if day is None or day.day != now.date():
        if day is not None:
            for event in day.events:
                if event.phase == "active":
                    finish(srv, event)
        cfg = config(srv)
        day = srv.invasion_day = Day(now.date(), plan_day(registry(srv), now.date(), cfg.per_day, cfg.warning_minutes))
    return day


def _online(srv: Any) -> list[Character]:
    """I giocatori connessi."""
    return [p.character for p in getattr(srv, "pcs", {}).values() if getattr(p, "character", None)]


def announce(srv: Any, key: str, **kw: Any) -> None:
    """Un avviso di sistema a tutti i connessi."""
    for ch in _online(srv):
        ch.message(ch.t(f"{P}.{key}", **kw))


def alive(event: Event) -> list[Any]:
    """Gli invasori ancora in gioco."""
    return [m for m in event.invaders if not m.is_dead and m.room is not None and not m.room.is_void]


def start(srv: Any, event: Event) -> None:
    """Comincia l'invasione: una selezione a caso dei tipi di invasore, ciascuno in un numero a caso, nelle stanze d'ingresso."""
    inv = registry(srv).invasions.get(event.invasion)
    event.phase = "active"
    if inv is None:
        event.phase = "done"
        return
    for kind in sample(inv.proto.invaders, randint(1, len(inv.proto.invaders))):
        for _ in range(randint(kind.min, kind.max)):
            mob = srv.mob_manager.get_new_instance(kind.mob)
            room = srv.room(choice(inv.proto.entry_rooms))
            if mob is None or room is None or room.is_void:
                continue
            if "AGGRESSIVE" not in {str(f).upper() for f in mob.flags}:
                mob.flags = [*mob.flags, "aggressive"]
            if inv.proto.siege_rooms:
                mob.flags = [*mob.flags, "stay_zone"]  # l'assedio resta nella zona invasa
            mob.ext["invasion"] = (event, kind.scalps)
            mob.silent_move = True
            try:
                room.enter(mob)
            finally:
                mob.silent_move = False
            event.invaders.append(mob)
    announce(srv, "started", zone=inv.name)


MARCH_EVERY = 4
"""Ogni quanti secondi gli invasori di un assedio fanno un passo verso le stanze da occupare."""


def besieged(event: Event, inv: Invasion) -> int:
    """Quanti invasori vivi sono nelle stanze d'assedio."""
    return sum(1 for m in alive(event) if m.room.vnum in inv.proto.siege_rooms)


def march(event: Event, inv: Invasion) -> None:
    """Un passo verso la stanza d'assedio piu' vicina per ogni invasore libero (in piedi, non in combattimento) che non c'e' ancora."""

    targets = set(inv.proto.siege_rooms)
    for mob in alive(event):
        if mob.room.vnum in targets or mob.fighting is not None or mob.position != Position.STANDING or mob.following is not None:
            continue
        way = find_path(mob.room, lambda r: r.vnum in targets, 1000, in_zone=True)
        if way is not None:
            move(mob, way.name.lower())


def finish(srv: Any, event: Event, lost: bool = False) -> None:
    """Fine dell'invasione: gli invasori rimasti se ne vanno e gli scalpi guadagnati (interi) vanno a chi e' connesso."""

    for mob in alive(event):
        vanish(mob)
    event.phase = "done"
    inv = registry(srv).invasions.get(event.invasion)
    announce(srv, "lost" if lost else "ended", zone=inv.name if inv else event.invasion)
    online = {c.name: c for c in _online(srv)}
    for name, fraction in event.earned.items():
        if (ch := online.get(name)) is not None:  # chi e' scollegato perde le frazioni
            award(ch, fraction)


def award(ch: Character, fraction: float) -> int:
    """Aggiunge a `ch` la frazione guadagnata alla rimanenza e gli assegna gli scalpi interi (al massimo `MAX_SCALPS`); ritorna quanti."""

    st = ch.ext["invasion"]
    total = st.scalp_fraction + fraction
    whole = max(0, min(int(total), MAX_SCALPS - st.scalps))
    st.scalp_fraction = total - int(total)
    st.invasions_joined = cap_counter(st.invasions_joined + 1, "invasions_joined", ch.name)  # colonne a 32 bit
    objectives.add(ch, "invasion_defences")  # VIGILANTE
    if whole > 0:
        st.scalps += whole
        st.scalps_total = cap_counter(st.scalps_total + whole, "scalps_total", ch.name)
        objectives.add(ch, "scalps_taken", whole)  # ASPORTATORE DI SCALPI
        ch.message(ch.t(f"{P}.scalps_awarded", count=whole, total=st.scalps))
    else:
        ch.message(ch.t(f"{P}.scalps_none"))
    return whole


def on_kill(killer: Any, victim: Any) -> None:
    """Un invasore e' morto: ogni giocatore del gruppo di chi l'ha ucciso, presente in stanza, ne ha una frazione di scalpo in parti uguali,
    con una quota in piu' per chi ha dato il colpo di grazia (`KILLER_BONUS`)."""

    tag = getattr(victim, "ext", {}).get("invasion")
    who = responsible(killer)
    if tag is None or who is None:
        return
    event, scalps = tag
    members = [m for m in (group_members(who) if who.grouped else []) if isinstance(m, Character) and m.player is not None and m is not who]
    n = len(members) + 1
    event.earned[who.name] = event.earned.get(who.name, 0.0) + scalps * (1 / n + (1 - 1 / n) * KILLER_BONUS)
    for m in members:
        event.earned[m.name] = event.earned.get(m.name, 0.0) + scalps * (1 - KILLER_BONUS) / n


def is_spared(ch: Any) -> bool:
    """Novizi e campioni (giocatori): gli invasori non li attaccano di loro iniziativa."""

    return not getattr(ch, "is_mob", False) and category(ch) in SPARED_CATEGORIES


def spares(mob: Any, target: Any) -> bool:
    """Gli invasori (mob con `ext["invasion"]`) non attaccano di loro iniziativa novizi e campioni."""
    return bool(getattr(mob, "ext", {}).get("invasion")) and is_spared(target)


def _advance(srv: Any, event: Event, inv: Invasion | None, cfg: Any, sec: int) -> None:
    """Porta avanti una sola invasione del giorno: preavviso, inizio, assedio riuscito, fine e marcia."""
    name = inv.name if inv else event.invasion
    if event.phase == "pending" and sec >= event.start - cfg.warning_minutes * 60:
        event.phase = "warned"
        if sec < event.start:
            announce(srv, "soon", zone=name, minutes=max(1, (event.start - sec + 59) // 60))
    if event.phase == "warned" and sec >= event.start:
        if sec < event.end:
            start(srv, event)
        else:
            event.phase = "done"  # il server era spento durante l'invasione
    elif event.phase == "active" and inv is not None and inv.proto.siege_rooms and besieged(event, inv) >= inv.proto.siege_threshold:
        finish(srv, event, lost=True)  # l'assedio e' riuscito
    elif event.phase == "active" and (sec >= event.end or not alive(event)):
        finish(srv, event)
    elif event.phase == "active" and inv is not None and inv.proto.siege_rooms and sec % MARCH_EVERY == 0:
        march(event, inv)


def _warn_entering(srv: Any, event: Event, inv: Invasion) -> None:
    """Avvisa chi e' appena entrato nella zona invasa (a meno che abbia `noavvisizona`) e aggiorna chi c'e'."""
    here = {c.name for c in _online(srv) if c.room is not None and c.room.zone_id == inv.zone}
    for ch in _online(srv):
        if ch.name in here and ch.name not in event.in_zone and not is_on(ch, "noavvisizona"):
            ch.message(ch.t(f"{P}.zone_warning", zone=inv.name))
    event.in_zone = here


def tick(srv: Any, now: datetime | None = None) -> None:
    """Un secondo: porta avanti il calendario (preavviso, inizio, fine) e avvisa chi e' appena entrato nella zona invasa."""

    cfg = config(srv)
    if not cfg.enabled:
        return
    now = now or datetime.now()
    day = today(srv, now)
    sec = now.hour * 3600 + now.minute * 60 + now.second
    reg = registry(srv)
    for event in day.events:
        _advance(srv, event, reg.invasions.get(event.invasion), cfg, sec)
    event = next((e for e in day.events if e.phase == "active"), None)
    inv = reg.invasions.get(event.invasion) if event else None
    if event is not None and inv is not None:
        _warn_entering(srv, event, inv)


def report(srv: Any, now: datetime | None = None) -> list[tuple[Event, Invasion | None]]:
    """Le invasioni di oggi che i giocatori possono sapere (`INVASIONI INFO`): finite, in corso e in preavviso, non quelle future."""
    now = now or datetime.now()
    reg = registry(srv)
    return [(e, reg.invasions.get(e.invasion)) for e in today(srv, now).events if e.phase in ("warned", "active", "done")]


def clock(seconds: int) -> str:
    """`HH:MM` di un secondo del giorno."""
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}"


def gmcp_info(srv: Any, now: datetime | None = None) -> dict[str, Any]:
    """Il pacchetto `Invasion.Info` del client italiano: `zona_invasa` (o `nessuna`), `minuti_inizio` (da quanti minuti dura),
    `prox_invasione` (la zona in preavviso o `nessuna`), `imminente` (0/1), `ora_inizio_tra` (minuti all'inizio) e `ora_inizio_e` (`HH:MM`).
    Il significato dei campi e' dedotto dai nomi (non e' documentato)."""
    now = now or datetime.now()
    sec = now.hour * 3600 + now.minute * 60 + now.second
    out: dict[str, Any] = {"zona_invasa": "nessuna", "minuti_inizio": 0, "prox_invasione": "nessuna", "imminente": 0, "ora_inizio_tra": 0, "ora_inizio_e": ""}
    if not config(srv).enabled:
        return out
    for event, inv in report(srv, now):
        name = inv.name if inv else event.invasion
        if event.phase == "active":
            out.update(zona_invasa=name, minuti_inizio=max(0, (sec - event.start) // 60))
        elif event.phase == "warned":
            out.update(prox_invasione=name, imminente=1, ora_inizio_tra=max(0, (event.start - sec + 59) // 60), ora_inizio_e=clock(event.start))
    return out
