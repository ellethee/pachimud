"""Le spedizioni di clan (`docs/spedizioni-di-clan.md`): il Cerchio di Comando lancia una spedizione, i membri connessi si uniscono entro `gather` secondi
(portati nella stanza d'ingresso), poi per `duration` secondi ogni mob ucciso da un partecipante nelle stanze della spedizione vale 1 scalpo al clan e a lui.
Finisce al raggiungimento dell'obiettivo (chiude chi porta lo scalpo decisivo), a fine tempo o a comando (chiude chi la lancia o chi la termina):
gloria e nota di diario al clan; chi chiude con almeno `MIN_SCALPS` scalpi suoi fa avanzare l'obiettivo di profilo.

Scelte inventate: una spedizione per clan e per definizione, solo in memoria (un riavvio le annulla), nessun divieto di fuga o di uscita, i mob delle stanze
tornano con i reset della zona. shortcut: i morti in spedizione muoiono normalmente; migliorare se serve la morte 'sicura' come nelle giostre."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from pachimud import objectives
from pachimud.character.character import Character
from pachimud.character.saving import is_immortal
from pachimud.extras.clan.rewards import award as _reward
from pachimud.extras.clan.rewards import spawn
from pachimud.extras.expedition.schema import Expedition
from pachimud.fight.responsible import responsible

_spawn = partial(spawn, label="spedizione: gloria non assegnata")
"""Il lavoro sul DB senza attesa (`extras/clan/rewards.py`)."""

CIRCLE = 2
"""Chi lancia o chiude una spedizione: livello sociale 1 o 2 (Cerchio di Comando)."""
MIN_SCALPS = 5
"""Scalpi personali minimi perche' chiudere la spedizione conti per l'obiettivo di profilo."""


@dataclass
class Run:
    """Una spedizione in corso: la definizione, il clan, chi l'ha lanciata, la fase (`gather`, `run`), gli scalpi per giocatore e da dove partono."""

    exp: Expedition
    clan: str
    leader: str
    until: float
    stage: str = "gather"
    scalps: dict[str, int] = field(default_factory=dict)
    origin: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        """Scalpi del clan."""
        return sum(self.scalps.values())


RUNS: list[Run] = []
"""Le spedizioni in corso (in memoria)."""


def now() -> float:
    """L'ora in secondi (separata per i test)."""
    return time.monotonic()


def catalog(srv: Any) -> dict[str, Expedition]:
    """Le spedizioni, per id. Le zone si caricano solo quando qualcuno ne visita una stanza: la prima volta si leggono i file di tutte,
    cosi' una spedizione si lancia anche se nessuno e' mai stato nella sua zona."""
    manager = srv.zone_manager
    if not manager.rooms.ext.get("expedition_scanned"):
        manager.rooms.ext["expedition_scanned"] = True
        from pachimud.extras.expedition.setup import load_zone_expeditions  # in funzione: setup importa questo modulo

        if hasattr(manager, "load_zones"):  # i gestori finti dei test non hanno zone
            if not manager.zones:
                manager.load_zones()
            for zone in list(manager.zones.values()):
                load_zone_expeditions(zone, manager)
    return manager.rooms.ext.setdefault("expedition", {})


def clan_of(ch: Any) -> str | None:
    """La sigla (minuscola) del clan di `ch`."""
    return getattr(ch, "clan_id", None)


def of_clan(tag: str | None) -> Run | None:
    """La spedizione del clan `tag`."""
    return next((r for r in RUNS if r.clan == tag), None)


def _tell(ch: Any, key: str, **kw: Any) -> None:
    ch.message(ch.t(f"commands.expedition.{key}", **kw))


def members_online(srv: Any, tag: str) -> list[Character]:
    """I membri connessi del clan `tag`, in ordine di nome."""
    people = (p.character for p in srv.pcs.values() if getattr(p, "character", None))
    return sorted((c for c in people if clan_of(c) == tag), key=lambda c: c.name)


def _announce(srv: Any, r: Run, key: str, **kw: Any) -> None:
    """Un annuncio ai membri connessi del clan."""
    for c in members_online(srv, r.clan):
        _tell(c, key, **kw)


def _send(ch: Character, vnum: int) -> None:
    """Porta `ch` nella stanza `vnum` smettendo di combattere."""
    from pachimud.fight.combat import stop_all_fighting_with  # in funzione: rompe un ciclo di import

    stop_all_fighting_with(ch)
    ch.fighting = None
    ch.move_to_room(vnum)


def launch(ch: Character, exp_id: str) -> str | None:
    """`ch` (del Cerchio di Comando) lancia la spedizione `exp_id` per il proprio clan; ritorna la chiave dell'errore o `None`."""
    tag = clan_of(ch)
    if tag is None or (ch.clan_social or 99) > CIRCLE:
        return "level"
    if (exp := catalog(ch.srv).get(exp_id)) is None:
        return "no_expedition"
    if of_clan(tag) or any(r.exp.id == exp.id for r in RUNS):
        return "busy"
    RUNS.append(Run(exp, tag, ch.name, now() + exp.gather))
    _announce(ch.srv, RUNS[-1], "launched", name=exp.name, leader=ch.name, seconds=exp.gather)
    return join(ch)


def join(ch: Character) -> str | None:
    """`ch` si unisce alla spedizione del suo clan durante il raduno; ritorna la chiave dell'errore o `None`."""
    r = of_clan(clan_of(ch))
    if r is None:
        return "none"
    if r.stage != "gather":
        return "closed"
    if ch.name in r.origin:
        return "already"
    if ch.room is None or ch.room.is_void or is_immortal(ch) or ch.fighting is not None:
        return "busy_you"
    r.origin[ch.name] = ch.room.vnum
    _send(ch, r.exp.room)
    _tell(ch, "joined", name=r.exp.name, seconds=max(0, int(r.until - now())))
    return None


def end(ch: Character) -> str | None:
    """Il Cerchio di Comando chiude la spedizione del clan; ritorna la chiave dell'errore o `None`."""
    r = of_clan(clan_of(ch))
    if r is None:
        return "none"
    if (ch.clan_social or 99) > CIRCLE:
        return "level"
    finish(ch.srv, r, ch.name)
    return None


def on_kill(killer: Any, victim: Any) -> None:
    """Evento `kill`: un mob ucciso da un partecipante in una stanza della spedizione vale uno scalpo; all'obiettivo la spedizione finisce."""
    who = responsible(killer)
    room = getattr(victim, "room", None)
    if not isinstance(who, Character) or not getattr(victim, "is_mob", False) or room is None or (r := of_clan(clan_of(who))) is None:
        return
    if r.stage != "run" or who.name not in r.origin or room.vnum not in (r.exp.rooms or [r.exp.room]):
        return
    r.scalps[who.name] = r.scalps.get(who.name, 0) + 1
    _tell(who, "scalp", victim=getattr(victim, "name", ""), mine=r.scalps[who.name], total=r.total, goal=r.exp.goal)
    if r.total >= r.exp.goal:
        finish(who.srv, r, who.name)


def finish(srv: Any, r: Run, finisher: str) -> None:
    """Fine: i partecipanti tornano dov'erano, gloria (`glory_win` se l'obiettivo e' raggiunto, piu' `glory_scalp` per scalpo) e diario al clan;
    chi chiude, connesso e con almeno `MIN_SCALPS` scalpi suoi, fa avanzare l'obiettivo di profilo."""
    if r in RUNS:
        RUNS.remove(r)
    people = {c.name: c for c in members_online(srv, r.clan)}
    for name, vnum in r.origin.items():
        if (c := people.get(name)) is not None and c.room is not None and not c.room.is_void:
            _send(c, vnum)
    won = r.total >= r.exp.goal
    glory = r.exp.glory_scalp * r.total + (r.exp.glory_win if won else 0)
    _announce(srv, r, "ended", name=r.exp.name, total=r.total, goal=r.exp.goal, result=srv.i18n.t(f"commands.expedition.{'success' if won else 'failure'}"))
    if (c := people.get(finisher)) is not None and r.scalps.get(finisher, 0) >= MIN_SCALPS:
        objectives.add(c, "expeditions_ended")
    note = srv.i18n.t(f"commands.expedition.diary.{'won' if won else 'lost'}", name=r.exp.name, total=r.total, goal=r.exp.goal, glory=glory)
    _spawn(_reward(srv, r.clan, glory, note))


def update(srv: Any) -> None:
    """Il giro al secondo: fine del raduno (senza partecipanti la spedizione salta) e fine del tempo."""
    t = now()
    for r in list(RUNS):
        if t < r.until:
            continue
        if r.stage == "gather" and r.origin:
            r.stage, r.until = "run", t + r.exp.duration
            for c in members_online(srv, r.clan):
                if c.name in r.origin:
                    _tell(c, "go", minutes=r.exp.duration // 60, goal=r.exp.goal)
        elif r.stage == "gather":
            RUNS.remove(r)
            _announce(srv, r, "cancelled", name=r.exp.name)
        else:
            finish(srv, r, r.leader)


def rescue(character: Any) -> None:
    """Evento `login`: chi rientra in una stanza di spedizione senza spedizione (riavvio) torna alla stanza iniziale."""
    srv, r = character.srv, of_clan(clan_of(character))
    spots = {v for e in catalog(srv).values() for v in (e.room, *e.rooms)}
    if character.room is not None and character.room.vnum in spots and (r is None or character.name not in r.origin):
        character.move_to_room(srv.start_room)


def stats_line(ch: Character) -> tuple[str, dict[str, Any]] | None:
    """La riga di stato per `expedition` senza argomenti: chiave e parametri, o `None` se il clan non ha spedizioni."""
    if (r := of_clan(clan_of(ch))) is None:
        return None
    left = max(0, int(r.until - now()))
    return f"status_{r.stage}", {"name": r.exp.name, "total": r.total, "goal": r.exp.goal, "mine": r.scalps.get(ch.name, 0),
                                 "seconds": left, "minutes": left // 60, "rest": left % 60, "people": len(r.origin)}
