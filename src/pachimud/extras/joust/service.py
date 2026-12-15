"""Le giostre di clan (`docs/giostre.md`): una squadra di ciascun clan, N contro N, in un'arena; chi cade e' eliminato (torna dov'era, a PF pieni,
senza cadavere ne' perdite); ogni avversario eliminato vale 1 punto; vince chi ha piu' punti (a parita', chi ha perso meno giocatori), poi pareggio.

Scelte dove il progetto non e' stato dato (tutte per arena in `joust*.yaml`): 60 s per accettare, 30 s di preparazione, 10 minuti di combattimento,
+10 gloria al vincitore e -5 allo sconfitto. Le squadre sono scelte all'accettazione fra i membri connessi e liberi (`size` = il minimo fra il richiesto e
i disponibili dei due clan). shortcut: le giostre sono in memoria, un riavvio le annulla; chi e' scollegato resta in gioco fino alla fine."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any

from pachimud import objectives
from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.character.saving import is_immortal
from pachimud.extras.joust.schema import Arena
from pachimud.fight.responsible import responsible

log = logging.getLogger(__name__)

CIRCLE = 2
"""Chi lancia o accetta una giostra: livello sociale 1 o 2 (Cerchio di Comando)."""
BLOCKED_COMMANDS = frozenset({"flee", "portal"})
BLOCKED_SPELLS = ("teleport", "word_of_recall", "portal", "succor", "astral_walk", "summon", "gate")
"""Comandi e incantesimi che portano fuori dall'arena (si cerca l'incantesimo per prefisso, da 3 lettere)."""


@dataclass
class Joust:
    """Una giostra: i due clan (`host` lancia, `guest` e' sfidato), l'arena, la fase (`offer`, `prepare`, `fight`), le squadre e i punti."""

    arena: Arena
    host: str
    guest: str
    size: int
    until: float
    stage: str = "offer"
    teams: dict[str, list[Character]] = field(default_factory=dict)
    origin: dict[str, int] = field(default_factory=dict)
    score: dict[str, int] = field(default_factory=dict)
    fallen: set[str] = field(default_factory=set)

    def side(self, ch: Any) -> str | None:
        """Il clan della squadra di `ch`, se partecipa."""
        return next((tag for tag, people in self.teams.items() if any(p is ch for p in people)), None)

    def standing(self, tag: str) -> int:
        """Quanti della squadra `tag` sono ancora in piedi."""
        return sum(p.name not in self.fallen for p in self.teams.get(tag, []))


JOUSTS: list[Joust] = []
"""Le giostre in corso (in memoria)."""
_TASKS: set[asyncio.Task[None]] = set()


def arenas(srv: Any) -> dict[str, Arena]:
    """Le arene caricate, per id."""
    return srv.zone_manager.rooms.ext.setdefault("joust", {})


def now() -> float:
    """L'ora in secondi (separata per i test)."""
    return time.monotonic()


def clan_of(ch: Any) -> str | None:
    """La sigla (minuscola) del clan di `ch`."""
    return getattr(ch, "clan_id", None)


def involved(tag: str) -> Joust | None:
    """La giostra in cui e' coinvolto il clan `tag`."""
    return next((j for j in JOUSTS if tag in (j.host, j.guest)), None)


def playing(ch: Any) -> Joust | None:
    """La giostra (in preparazione o in corso) in cui `ch` e' in squadra e non e' ancora stato eliminato."""
    return next((j for j in JOUSTS if j.stage != "offer" and j.side(ch) is not None and ch.name not in j.fallen), None)


def _tell(ch: Any, key: str, **kw: Any) -> None:
    ch.message(ch.t(f"commands.joust.{key}", **kw))


def online(srv: Any) -> list[Character]:
    """I giocatori connessi."""
    return [p.character for p in srv.pcs.values() if getattr(p, "character", None)]


def members_online(srv: Any, tag: str) -> list[Character]:
    """I membri connessi del clan `tag`, in ordine di nome."""
    return sorted((c for c in online(srv) if clan_of(c) == tag), key=lambda c: c.name)


def leaders_online(srv: Any, tag: str) -> list[Character]:
    """I membri connessi del Cerchio di Comando di `tag`."""
    return [c for c in members_online(srv, tag) if (c.clan_social or 99) <= CIRCLE]


def available(srv: Any, tag: str) -> list[Character]:
    """I membri di `tag` che possono andare in arena: connessi, in gioco, non immortali, non in combattimento."""
    return [c for c in members_online(srv, tag) if c.room is not None and not c.room.is_void and not is_immortal(c) and c.fighting is None
            and playing(c) is None]


def free_arena(srv: Any) -> Arena | None:
    """La prima arena che nessuna giostra sta usando."""
    used = {j.arena.id for j in JOUSTS}
    return next((a for a in arenas(srv).values() if a.id not in used), None)


def _announce(srv: Any, j: Joust, key: str, **kw: Any) -> None:
    """Un annuncio ai due clan."""
    for tag in (j.host, j.guest):
        for c in members_online(srv, tag):
            _tell(c, key, **kw)


def propose(ch: Character, size: int, target_tag: str) -> str | None:
    """`ch` (del Cerchio di Comando) sfida il clan `target_tag` con squadre di `size`; ritorna la chiave dell'errore o `None`."""
    srv, mine = ch.srv, clan_of(ch)
    if mine is None or (ch.clan_social or 99) > CIRCLE:
        return "level"
    if target_tag == mine:
        return "self"
    if involved(mine) or involved(target_tag):
        return "busy"
    if (arena := free_arena(srv)) is None:
        return "no_arena"
    if not leaders_online(srv, target_tag):
        return "no_leader"
    if size < 1 or size > arena.max_size:
        return "size"
    JOUSTS.append(Joust(arena, mine, target_tag, size, now() + arena.offer))
    for c in leaders_online(srv, target_tag):
        _tell(c, "asked", host=mine.upper(), size=size, arena=arena.name, seconds=arena.offer)
    _tell(ch, "sent", guest=target_tag.upper(), seconds=arena.offer)
    return None


def answer(ch: Character, yes: bool) -> str | None:
    """Il clan sfidato risponde (`ch` del Cerchio di Comando); ritorna la chiave dell'errore o `None`."""
    tag = clan_of(ch)
    j = involved(tag) if tag else None
    if j is None or j.stage != "offer" or j.guest != tag:
        return "no_offer"
    if (ch.clan_social or 99) > CIRCLE:
        return "level"
    if not yes:
        JOUSTS.remove(j)
        _announce(ch.srv, j, "refused", guest=j.guest.upper())
        return None
    return begin(ch.srv, j)


def begin(srv: Any, j: Joust) -> str | None:
    """Scelte le squadre (uguali: il minimo fra il richiesto e i disponibili dei due clan), le porta in arena; senza giocatori la giostra salta."""
    a, b = available(srv, j.host), available(srv, j.guest)
    size = min(j.size, len(a), len(b))
    if size == 0:
        JOUSTS.remove(j)
        _announce(srv, j, "cancelled")
        return None
    j.size, j.stage, j.until = size, "prepare", now() + j.arena.prepare
    j.teams = {j.host: a[:size], j.guest: b[:size]}
    j.score = {j.host: 0, j.guest: 0}
    for tag, room in ((j.host, j.arena.room_a), (j.guest, j.arena.room_b)):
        for c in j.teams[tag]:
            j.origin[c.name] = c.room.vnum
            _send(c, room)
            _tell(c, "entered", arena=j.arena.name, seconds=j.arena.prepare)
    return None


def _send(ch: Character, vnum: int) -> None:
    """Porta `ch` nella stanza `vnum` smettendo di combattere."""
    from pachimud.fight.combat import stop_all_fighting_with  # in funzione: rompe un ciclo di import

    stop_all_fighting_with(ch)
    ch.fighting = None
    ch.move_to_room(vnum)


def eliminate(j: Joust, victim: Character, killer: Any) -> None:
    """Un giocatore e' eliminato: PF pieni, torna dov'era; chi lo ha colpito (della squadra avversaria) segna 1 punto."""
    who, tag = responsible(killer), j.side(victim)
    j.fallen.add(victim.name)
    victim.hit_points_current, victim.position = victim.hit_points_max, Position.STANDING
    _send(victim, j.origin.get(victim.name, victim.srv.start_room))
    _tell(victim, "eliminated")
    other = j.guest if tag == j.host else j.host
    if isinstance(who, Character) and j.side(who) == other and j.stage == "fight":
        j.score[other] += 1
        objectives.add(who, "joust_points", arena_ok=True)
        _tell(who, "point", victim=victim.name, points=j.score[other])
    if j.standing(tag or "") == 0:
        finish(victim.srv, j)


def saver(victim: Any, killer: Any) -> bool:
    """Regola `death_save`: in giostra la morte e' una eliminazione."""
    if not isinstance(victim, Character) or (j := playing(victim)) is None:
        return False
    eliminate(j, victim, killer)
    return True


def allows_pvp(ch: Any, target: Any) -> bool:
    """Regola `pvp_allowed`: i due sono in squadre avversarie della stessa giostra, in corso e non eliminati."""
    j = playing(ch)
    return j is not None and j.stage == "fight" and playing(target) is j and j.side(ch) != j.side(target)


def no_quit(ch: Any) -> str | None:
    """Regola `quit_blocker`: in giostra non si esce dal gioco."""
    return "commands.joust.no_quit" if isinstance(ch, Character) and playing(ch) is not None else None


def intercept(ch: Any, command: Any, args: list[str]) -> bool:
    """Intercettatore: in giostra niente fuga, portali, teletrasporti, richiami (comandi e incantesimi); `True` consuma il comando."""
    if not isinstance(ch, Character) or playing(ch) is None:
        return False
    word = args[0].strip("'\"").lower() if args else ""
    if command.name in BLOCKED_COMMANDS or (command.name == "cast" and len(word) >= 3 and any(s.startswith(word) for s in BLOCKED_SPELLS)):
        _tell(ch, "no_escape")
        return True
    return False


def finish(srv: Any, j: Joust) -> None:
    """Fine: chi e' in piedi torna dov'era, vince chi ha piu' punti (a parita' chi ha perso meno), gloria e note di diario ai due clan."""
    if j in JOUSTS:
        JOUSTS.remove(j)
    for people in j.teams.values():
        for c in people:
            home = j.origin.get(c.name, srv.start_room)
            if c.name not in j.fallen and c.room is not None and not c.room.is_void and home is not None:
                _send(c, home)
    host, guest = j.host, j.guest
    lost = {t: len(j.teams[t]) - j.standing(t) for t in (host, guest)}
    rank = {t: (j.score[t], -lost[t]) for t in (host, guest)}
    winner = None if rank[host] == rank[guest] else host if rank[host] > rank[guest] else guest
    result = {t: "draw" if winner is None else "won" if winner == t else "lost" for t in (host, guest)}
    delta = {t: j.arena.glory_win if result[t] == "won" else -j.arena.glory_loss if result[t] == "lost" else 0 for t in (host, guest)}
    for c in online(srv):
        _tell(c, "ended", a=host.upper(), b=guest.upper(), pa=j.score[host], pb=j.score[guest])
    for tag, other in ((host, guest), (guest, host)):
        note = srv.i18n.t(f"commands.joust.diary.{result[tag]}", other=other.upper(), mine=j.score[tag], theirs=j.score[other], glory=abs(delta[tag]))
        _spawn(_reward(srv, tag, delta[tag], note))


async def _reward(srv: Any, tag: str, delta: int, note: str) -> None:
    """Gloria e nota di diario al clan `tag` (sul DB)."""
    from pachimud.extras.clan import service as clans  # in funzione: l'estensione dei clan puo' non essere accesa

    clan = await clans.clan_by_tag(srv, tag)
    if clan is not None:
        if delta:
            await clans.add_glory(srv, clan, delta)
        await clans.diary_add(srv, clan.id, note)


def _spawn(coro: Any) -> None:
    """Avvia il lavoro sul DB senza attenderlo; l'errore viene registrato (le giostre non si fermano per questo)."""
    task = asyncio.get_running_loop().create_task(coro)
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)
    task.add_done_callback(lambda t: t.cancelled() or t.exception() is None or log.error("giostra: gloria non assegnata", exc_info=t.exception()))


def update(srv: Any) -> None:
    """Il giro al secondo: offerte scadute, fine della preparazione, fine del tempo."""
    t = now()
    for j in list(JOUSTS):
        if t < j.until:
            continue
        if j.stage == "offer":
            JOUSTS.remove(j)
            _announce(srv, j, "expired", guest=j.guest.upper())
        elif j.stage == "prepare":
            j.stage, j.until = "fight", t + j.arena.duration
            for people in j.teams.values():
                for c in people:
                    _tell(c, "go", minutes=j.arena.duration // 60)
        else:
            finish(srv, j)


def rescue(character: Any) -> None:
    """Evento `login`: chi rientra in un'arena senza giostra (riavvio durante una giostra) torna alla stanza iniziale."""
    srv = character.srv
    spots = {v for a in arenas(srv).values() for v in (a.room_a, a.room_b)}
    if character.room is not None and character.room.vnum in spots and playing(character) is None:
        character.move_to_room(srv.start_room)


def stats_line(ch: Character) -> tuple[str, dict[str, Any]] | None:
    """La riga di stato per `joust` senza argomenti: chiave e parametri, o `None` se non c'e' nulla."""
    tag = clan_of(ch)
    if tag is None or (j := involved(tag)) is None:
        return None
    left = max(0, int(j.until - now()))
    return f"status_{j.stage}", {"host": j.host.upper(), "guest": j.guest.upper(), "a": j.score.get(j.host, 0), "b": j.score.get(j.guest, 0),
                                 "seconds": left, "minutes": left // 60}


STAGES = {"offer": "offerta", "prepare": "preparazione", "fight": "combattimento"}
"""Fase della giostra -> parola di `Clan.Joust.fase`."""


def gmcp_info(player: Any) -> dict[str, Any]:
    """`Clan.Joust` (client grafico italiano): la giostra in cui e' il clan del giocatore; fuori da una giostra `in_corso` 0, `nessuna` e il resto vuoto.
    `in_piedi` conta chi non e' ancora eliminato nelle due squadre; `minuti` e' il tempo alla fine della fase."""
    ch = player.character
    tag = clan_of(ch)
    j = involved(tag) if tag else None
    if tag is None or j is None:
        return {"in_corso": 0, "fase": "nessuna", "arena": "", "clan": tag or "", "avversario": "", "punti": 0, "punti_avversario": 0,
                "in_piedi": 0, "in_piedi_avversario": 0, "minuti": 0}
    other = j.guest if tag == j.host else j.host
    return {"in_corso": int(j.stage == "fight"), "fase": STAGES.get(j.stage, j.stage), "arena": j.arena.name, "clan": tag.upper(), "avversario": other.upper(),
            "punti": j.score.get(tag, 0), "punti_avversario": j.score.get(other, 0), "in_piedi": j.standing(tag), "in_piedi_avversario": j.standing(other),
            "minuti": max(0, int(j.until - now())) // 60}
