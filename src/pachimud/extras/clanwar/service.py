"""Le guerre di clan (`docs/guerre-di-clan.md`): dichiarazione del Cerchio di Guerra (livello militare 1-2), accettazione, attesa, 24 ore di guerra,
1 punto per ogni avversario ucciso, gloria al vincitore e a chi perde, diario dei due clan.

Le guerre vive stanno in `WARS` (in memoria) e a ogni cambio si scrivono nella tabella `clan_war`: all'avvio si ricaricano, un riavvio non le annulla. Il modo di morire
(`pk` o `safe`) e i tempi sono in `extension_settings.clanwar`. shortcut: le sigle dei clan sono testo (un clan sciolto lascia la guerra, che finisce comunque
dando gloria a nessuno), e il conteggio e' per uccisione del giocatore (un decesso senza uccisore non vale)."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select

from pachimud import objectives
from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.extras.clanwar.models import ClanWar
from pachimud.extras.clanwar.settings import Settings, load
from pachimud.fight.responsible import responsible

log = logging.getLogger(__name__)

CIRCLE = 2
"""Chi dichiara o accetta: livello militare 1 o 2 (Cerchio di Guerra)."""
WARLORD_TOTAL, WARLORD_SINGLE = 800, 20
"""SIGNORE DELLA GUERRA: punteggio del suo clan e uccisioni personali minime alla fine della guerra."""
LIVE = ("offer", "scheduled", "active")
"""Gli stati di una guerra non ancora finita."""


@dataclass
class War:
    """Una guerra viva: `host` dichiara, `guest` e' sfidato."""

    id: int
    host: str
    guest: str
    state: str
    declared_at: datetime
    start_at: datetime
    end_at: datetime
    score: dict[str, int] = field(default_factory=dict)
    kills: dict[str, int] = field(default_factory=dict)
    """Le uccisioni di ogni giocatore (nome) in questa guerra; in memoria, un riavvio le azzera (shortcut)."""

    def side(self, tag: str | None) -> str | None:
        """`tag` se e' uno dei due clan."""
        return tag if tag in (self.host, self.guest) else None

    def other(self, tag: str) -> str:
        """L'avversario di `tag`."""
        return self.guest if tag == self.host else self.host


WARS: list[War] = []
"""Le guerre non finite (in memoria, specchio della tabella)."""
_TASKS: set[asyncio.Task[None]] = set()


def now() -> datetime:
    """L'ora (UTC), separata per i test."""
    return datetime.now(UTC)


def clan_of(ch: Any) -> str | None:
    """La sigla (minuscola) del clan di `ch`."""
    return getattr(ch, "clan_id", None)


def in_circle(ch: Any) -> bool:
    """`ch` e' del Cerchio di Guerra (livello militare 1 o 2) del suo clan."""
    return clan_of(ch) is not None and (getattr(ch, "clan_military", None) or 99) <= CIRCLE


def involved(tag: str) -> War | None:
    """La guerra viva in cui e' coinvolto il clan `tag`."""
    return next((w for w in WARS if tag in (w.host, w.guest)), None)


def active_between(a: str | None, b: str | None) -> War | None:
    """La guerra in corso tra i clan `a` e `b` (diversi)."""
    return next((w for w in WARS if w.state == "active" and a != b and {a, b} == {w.host, w.guest}), None)


def _tell(ch: Any, key: str, **kw: Any) -> None:
    ch.message(ch.t(f"commands.clanwar.{key}", **kw))


def online(srv: Any) -> list[Character]:
    """I giocatori connessi."""
    return [p.character for p in srv.pcs.values() if getattr(p, "character", None)]


def clan_online(srv: Any, tag: str, circle: bool = False) -> list[Character]:
    """I membri connessi del clan `tag` (solo il Cerchio di Guerra con `circle`)."""
    return [c for c in online(srv) if clan_of(c) == tag and (not circle or in_circle(c))]


def _announce(srv: Any, w: War, key: str, **kw: Any) -> None:
    """Un annuncio ai due clan."""
    for tag in (w.host, w.guest):
        for c in clan_online(srv, tag):
            _tell(c, key, host=w.host.upper(), guest=w.guest.upper(), **kw)


def _row(w: War, row: ClanWar) -> ClanWar:
    """Copia la guerra viva nella riga della tabella."""
    row.host, row.guest, row.state, row.declared_at, row.start_at, row.end_at = w.host, w.guest, w.state, w.declared_at, w.start_at, w.end_at
    row.score_host, row.score_guest = w.score.get(w.host, 0), w.score.get(w.guest, 0)
    return row


async def _save(srv: Any, w: War, ended: bool = False) -> None:
    """Scrive la guerra sul DB (la crea se non ha ancora un id: ritorna con `w.id` valido)."""
    async with srv.get_session() as s:
        row = await s.get(ClanWar, w.id) if w.id else None
        if row is None:
            row = ClanWar(start_at=w.start_at, end_at=w.end_at)
            s.add(row)
        _row(w, row)
        if ended:
            row.ended_at = now()
        await s.commit()
        w.id = row.id


def _spawn(coro: Any) -> None:
    """Avvia il lavoro sul DB senza attenderlo; l'errore si registra (la guerra non si ferma per questo)."""
    task = asyncio.get_running_loop().create_task(coro)
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)
    task.add_done_callback(lambda t: t.cancelled() or t.exception() is None or log.error("guerra di clan: scrittura non riuscita", exc_info=t.exception()))


async def load_wars(srv: Any) -> None:
    """All'avvio: ricarica le guerre non finite; impostazioni sbagliate fermano l'avvio con l'errore di Pydantic."""
    load(srv)
    async with srv.get_session() as s:
        rows = (await s.execute(select(ClanWar).where(ClanWar.state.in_(LIVE)))).scalars().all()
    WARS[:] = [War(r.id, r.host, r.guest, r.state, r.declared_at, r.start_at, r.end_at, {r.host: r.score_host, r.guest: r.score_guest}) for r in rows]


async def recently_ended(srv: Any, a: str, b: str, cfg: Settings) -> bool:
    """I due clan hanno finito una guerra da meno di `cooldown_hours`."""
    since = now() - timedelta(hours=cfg.cooldown_hours)
    async with srv.get_session() as s:
        rows = (await s.execute(select(ClanWar.host, ClanWar.guest, ClanWar.ended_at).where(ClanWar.state == "ended", ClanWar.ended_at.is_not(None)))).all()
    return any({r[0], r[1]} == {a, b} and r[2].replace(tzinfo=r[2].tzinfo or UTC) >= since for r in rows)


async def propose(ch: Character, target: str, hours: int) -> str | None:
    """`ch` (del Cerchio di Guerra) dichiara guerra al clan `target`, che comincera' fra `hours` ore; ritorna il nome dell'errore o `None`."""
    srv, mine, cfg = ch.srv, clan_of(ch), load(ch.srv)
    if not in_circle(ch):
        return "level"
    if target == mine:
        return "self"
    if abs(hours - cfg.start_hours) > cfg.start_tolerance:
        return "hours"
    if involved(str(mine)) or involved(target):
        return "busy"
    if await recently_ended(srv, str(mine), target, cfg):
        return "cooldown"
    start = now() + timedelta(hours=hours)
    w = War(0, str(mine), target, "offer", now(), start, start + timedelta(hours=cfg.duration_hours), {str(mine): 0, target: 0})
    await _save(srv, w)
    WARS.append(w)
    for c in clan_online(srv, target, circle=True):
        _tell(c, "asked", host=w.host.upper(), hours=hours, accept=cfg.accept_hours)
    _tell(ch, "sent", guest=target.upper(), accept=cfg.accept_hours)
    return None


async def answer(ch: Character, yes: bool) -> str | None:
    """Il Cerchio di Guerra sfidato risponde; ritorna il nome dell'errore o `None`."""
    tag = clan_of(ch)
    w = involved(tag) if tag else None
    if w is None or w.state != "offer" or w.guest != tag:
        return "no_offer"
    if not in_circle(ch):
        return "level"
    w.state = "scheduled" if yes else "refused"
    if not yes:
        WARS.remove(w)
    await _save(ch.srv, w, ended=not yes)
    _announce(ch.srv, w, "accepted" if yes else "refused", at=w.start_at.strftime("%d/%m %H:%M"))
    return None


def score(victim: Any, killer: Any) -> bool:
    """Un giocatore e' stato ucciso: se i due sono di clan in guerra attiva, 1 punto a chi ha ucciso; ritorna `True` se la morte conta."""
    who = responsible(killer)
    if not (isinstance(victim, Character) and isinstance(who, Character)) or (w := active_between(clan_of(victim), clan_of(who))) is None:
        return False
    tag = str(clan_of(who))
    w.score[tag] = w.score.get(tag, 0) + 1
    objectives.add(who, "war_points", arena_ok=True)
    w.kills[who.name] = w.kills.get(who.name, 0) + 1
    _spawn(_save(victim.srv, w))
    _tell(who, "point", victim=victim.name, points=w.score[tag])
    return True


def on_death(victim: Any, killer: Any) -> None:
    """Evento `death`: in modalita' `pk` la morte e' quella normale, qui si conta solo il punto."""
    if WARS and load(victim.srv).mode == "pk":
        score(victim, killer)


def saver(victim: Any, killer: Any) -> bool:
    """Regola `death_save`: in modalita' `safe` chi muore in guerra torna alla stanza iniziale a PF pieni, senza cadavere ne' perdite."""
    if not WARS or not isinstance(victim, Character) or load(victim.srv).mode != "safe" or not score(victim, killer):
        return False
    from pachimud.fight.combat import stop_all_fighting_with  # in funzione: rompe un ciclo di import

    stop_all_fighting_with(victim)
    victim.fighting = None
    victim.hit_points_current, victim.position = victim.hit_points_max, Position.STANDING
    victim.move_to_room(victim.srv.start_room)
    _tell(victim, "fallen")
    return True


def allows_pvp(ch: Any, target: Any) -> bool:
    """Regola `pvp_allowed`: i due sono di clan in guerra attiva tra loro."""
    return active_between(clan_of(ch), clan_of(target)) is not None


def finish(srv: Any, w: War) -> None:
    """Fine: vince chi ha piu' punti (pari: pareggio), gloria e note di diario ai due clan."""
    if w in WARS:
        WARS.remove(w)
    w.state = "ended"
    _spawn(_save(srv, w, ended=True))
    cfg = load(srv)
    a, b = w.score.get(w.host, 0), w.score.get(w.guest, 0)
    winner = None if a == b else w.host if a > b else w.guest
    for c in online(srv):
        if (tag := clan_of(c)) in (w.host, w.guest) and w.score.get(str(tag), 0) >= WARLORD_TOTAL and w.kills.get(c.name, 0) >= WARLORD_SINGLE:
            objectives.add(c, "wars_finished", arena_ok=True)  # SIGNORE DELLA GUERRA
        _tell(c, "ended", host=w.host.upper(), guest=w.guest.upper(), a=a, b=b)
    for tag in (w.host, w.guest):
        result = "draw" if winner is None else "won" if winner == tag else "lost"
        delta = cfg.glory_win if result == "won" else -cfg.glory_loss if result == "lost" else 0
        mine, theirs = (a, b) if tag == w.host else (b, a)
        note = srv.i18n.t(f"commands.clanwar.diary.{result}", other=w.other(tag).upper(), mine=mine, theirs=theirs, glory=abs(delta))
        _spawn(_reward(srv, tag, delta, note))


async def _reward(srv: Any, tag: str, delta: int, note: str) -> None:
    """Gloria e nota di diario al clan `tag` (sul DB)."""
    from pachimud.extras.clan import service as clans  # in funzione: l'estensione dei clan puo' non essere accesa

    clan = await clans.clan_by_tag(srv, tag)
    if clan is not None:
        if delta:
            await clans.add_glory(srv, clan, delta)
        await clans.diary_add(srv, clan.id, note)


def update(srv: Any) -> None:
    """Il giro al secondo: dichiarazioni scadute, inizio, fine."""
    if not WARS:
        return
    t, cfg = now(), load(srv)
    for w in list(WARS):
        if w.state == "offer" and t >= min(w.declared_at + timedelta(hours=cfg.accept_hours), w.start_at):
            WARS.remove(w)
            w.state = "expired"
            _spawn(_save(srv, w, ended=True))
            _announce(srv, w, "expired")
        elif w.state == "scheduled" and t >= w.start_at:
            w.state = "active"
            _spawn(_save(srv, w))
            _announce(srv, w, "go", hours=cfg.duration_hours)
        elif w.state == "active" and t >= w.end_at:
            finish(srv, w)


def remind(character: Any) -> None:
    """Evento `login`: al Cerchio di Guerra sfidato ricorda la dichiarazione ancora senza risposta."""
    tag = clan_of(character)
    if tag and in_circle(character) and (w := involved(tag)) is not None and w.state == "offer" and w.guest == tag:
        _tell(character, "pending", host=w.host.upper())


def stats_line(ch: Character) -> tuple[str, dict[str, Any]] | None:
    """La riga di stato per `clanwar` senza argomenti: chiave e parametri, o `None` se non c'e' nulla."""
    tag = clan_of(ch)
    if tag is None or (w := involved(tag)) is None:
        return None
    target = w.end_at if w.state == "active" else w.start_at
    left = max(0, int((target - now()).total_seconds()))
    return f"status_{w.state}", {"host": w.host.upper(), "guest": w.guest.upper(), "a": w.score.get(w.host, 0), "b": w.score.get(w.guest, 0),
                                 "hours": left // 3600, "minutes": left % 3600 // 60}


WAR_STATES = {"offer": "offerta", "scheduled": "programmata", "active": "attiva"}
"""Stato della guerra -> parola di `Clan.War.stato`."""


def gmcp_info(player: Any) -> dict[str, Any]:
    """`Clan.War` (client grafico italiano): la guerra in cui e' il clan del giocatore; fuori da una guerra `in_corso` 0, `nessuna` e il resto vuoto.
    `minuti` e' il tempo all'inizio (guerra programmata) o alla fine (guerra attiva), in minuti."""
    ch = player.character
    tag = clan_of(ch)
    w = involved(tag) if tag else None
    if tag is None or w is None:
        return {"in_corso": 0, "stato": "nessuna", "clan": tag or "", "avversario": "", "punti": 0, "punti_avversario": 0, "minuti": 0}
    target = w.end_at if w.state == "active" else w.start_at
    return {"in_corso": int(w.state == "active"), "stato": WAR_STATES.get(w.state, w.state), "clan": tag.upper(), "avversario": w.other(tag).upper(),
            "punti": w.score.get(tag, 0), "punti_avversario": w.score.get(w.other(tag), 0), "minuti": max(0, int((target - now()).total_seconds())) // 60}
