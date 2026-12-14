"""Sfide uno contro uno e arena (manuale del giocatore 8.3, pp. 111-113).

Il PKILL e' vietato dal nucleo (salvo nelle stanze `ARENA`, dove la morte non costa nulla); questa estensione lo ammette durante una sfida
mortale (regole `pvp_allowed`, `death_rule` e `quit_blocker` di `pachimud.hooks`). Una sfida si fa in tre passi (`SFIDA <pg> <oggetto>`, ciascuno entro un minuto): lo sfidante mette in palio un oggetto, lo
sfidato accetta mettendone uno a sua volta, lo sfidante conferma. Poi passano 5 minuti di preparazione e la sfida dura 10 minuti
reali. Chi vince (anche con un seguace) ottiene l'oggetto dell'avversario e punti-sfida; chi perde lascia l'oggetto e il 5% dei punti
esperienza (niente hole ne' perdita di livello); scaduto il tempo senza morti non vince nessuno. Durante la sfida non si esce dal gioco.

Ambiguita' del manuale, risolte con costanti: i punti-sfida di una vittoria (non quantificati). Non c'e': scommesse e quotazione,
`VISUALE`, calo lento dei punti, titoli e poteri dei Cavalieri dell'Apocalisse (vedi il rapporto di F10.11 E1).
shortcut: la classifica e' dei soli giocatori connessi; il cadavere dello sconfitto non e' protetto dal saccheggio."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pachimud.character.character import Character
from pachimud import objectives
from pachimud.fight.responsible import responsible

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

STEP_SECONDS = 60
"""Il tempo che ognuno dei passi ha per essere compiuto."""
PREPARATION_SECONDS = 5 * 60
"""Dalla conferma all'inizio della sfida."""
DURATION_SECONDS = 10 * 60
"""Durata della sfida (tempo reale)."""
EXP_LOSS_PERCENT = 5
"""Punti esperienza persi dallo sconfitto."""
POINTS_PER_WIN = 100
"""Punti-sfida di una vittoria (non quantificati dal manuale)."""
RANKING_FROM = 200
"""Punti-sfida per entrare in classifica."""


@dataclass
class Duel:
    """Una sfida: i due duellanti, gli oggetti in palio, il passo raggiunto (1 lanciata, 2 accettata, 3 confermata) e i tempi."""

    challenger: Character
    challenged: Character
    stake_a: Any
    stake_b: Any = None
    stage: int = 1
    offered_at: float = 0.0
    start_at: float = 0.0
    end_at: float = 0.0
    started: bool = False

    def has(self, ch: Any) -> bool:
        """`ch` e' uno dei due duellanti."""
        return ch is self.challenger or ch is self.challenged

    def other(self, ch: Any) -> Character:
        """L'avversario di `ch`."""
        return self.challenged if ch is self.challenger else self.challenger


DUELS: list[Duel] = []
"""Le sfide in corso (in memoria: un riavvio le annulla)."""


def now() -> float:
    """L'ora reale (si sostituisce nei test)."""
    return time.time()


def stats(ch: Character) -> dict[str, int]:
    """Vittorie, sconfitte e punti-sfida del personaggio, creati se mancano."""
    for key in ("wins", "losses", "points"):
        ch.ext["challenge"].data.setdefault(key, 0)
    return ch.ext["challenge"].data


def find(ch: Any) -> Duel | None:
    """La sfida di `ch` ancora valida (le offerte scadute vengono tolte)."""
    expire_offers()
    return next((d for d in DUELS if d.has(ch)), None)


def active(ch: Any) -> Duel | None:
    """La sfida mortale di `ch` dichiarata definitivamente (preparazione compresa)."""
    d = find(ch)
    return d if d is not None and d.stage == 3 else None


def expire_offers() -> None:
    """Toglie le sfide che non hanno compiuto il loro passo entro un minuto."""
    t = now()
    for d in [d for d in DUELS if d.stage < 3 and t - d.offered_at > STEP_SECONDS]:
        DUELS.remove(d)
        _tell(d.challenger, "fight.duel.expired", other=d.challenged.name)
        _tell(d.challenged, "fight.duel.expired", other=d.challenger.name)


def _tell(ch: Character, key: str, **kw: Any) -> None:
    """Un messaggio a `ch`, tradotto."""
    ch.message(ch.t(key, **kw))


def _everyone_online(srv: Any) -> list[Character]:
    """I giocatori connessi."""
    return [p.character for p in srv.pcs.values() if getattr(p, "character", None)]


def announce(srv: Any, key: str, **kw: Any) -> None:
    """Un annuncio pubblico del Banditore a tutti i connessi."""
    for ch in _everyone_online(srv):
        _tell(ch, key, **kw)


def request(ch: Character, target: Character, item_word: str) -> None:
    """`sfida <pg> <oggetto>`: il passo successivo della sfida tra `ch` e `target`."""
    from pachimud.shop import keeper  # in funzione: rompe un ciclo di import

    existing = find(ch)
    if target is ch:
        _tell(ch, "fight.duel.self")
        return
    if existing is not None and not existing.has(target):
        _tell(ch, "fight.duel.busy")
        return
    if existing is None and find(target) is not None:
        _tell(ch, "fight.duel.target_busy", target=target.name)
        return
    if existing is not None and existing.stage == 3:
        _tell(ch, "fight.duel.already")
        return
    if existing is not None and existing.challenger is ch and existing.stage == 2:  # passo 3: la conferma non vuole un oggetto
        existing.stage = 3
        existing.start_at = now() + PREPARATION_SECONDS
        existing.end_at = existing.start_at + DURATION_SECONDS
        announce(ch.srv, "fight.duel.declared", a=ch.name, b=target.name, minutes=PREPARATION_SECONDS // 60)
        return
    if existing is not None and existing.challenger is ch:  # lo sfidante che ripete il passo 1
        _tell(ch, "fight.duel.waiting", target=target.name)
        return
    item = keeper.find_item(ch.inventory, item_word, ch) if item_word else None
    if item is None or item.no_drop:
        _tell(ch, "fight.duel.no_item")
    elif existing is None:  # passo 1
        DUELS.append(Duel(ch, target, item, offered_at=now()))
        _tell(ch, "fight.duel.offered", target=target.name, object=item.short_description)
        _tell(target, "fight.duel.received", player=ch.name, object=item.short_description)
    else:  # passo 2: lo sfidato accetta
        existing.stake_b, existing.stage, existing.offered_at = item, 2, now()
        _tell(ch, "fight.duel.accepted", target=target.name, object=item.short_description)
        _tell(target, "fight.duel.accepted_by", player=ch.name, object=item.short_description)


def _swap_stake(loser: Character, winner: Character, item: Any) -> None:
    """L'oggetto in palio dello sconfitto passa al vincitore (se lo ha ancora nell'inventario)."""
    if item is not None and item in loser.inventory:
        loser.inventory.remove(item)
        winner.inventory.append(item)
        loser.link_for_save(winner)  # l'oggetto cambia di mano: i due si salvano insieme (`Character.link_for_save`)
        _tell(winner, "fight.duel.prize", object=item.short_description)


def allows_pvp(ch: Any, target: Any) -> bool:
    """Regola `pvp_allowed`: i due si possono colpire durante la loro sfida, iniziata (in preparazione no)."""
    d = active(ch)
    return d is not None and d.has(target) and d.started


def settle(victim: Any, killer: Any) -> bool:
    """Regola `death_rule`, chiamata prima che un giocatore muoia: chiude la sfida se a ucciderlo e' l'avversario (o un suo seguace) e ritorna `True` se
    la normale perdita di esperienza non va applicata (sfida: c'e' il 5%; l'arena la gestisce il nucleo)."""
    if not isinstance(victim, Character) or victim.player is None:
        return False
    d, who = active(victim), responsible(killer)
    if d is not None and d.started and who is not None and d.has(who) and who is not victim:
        winner = d.other(victim)
        mine = d.stake_a if victim is d.challenger else d.stake_b
        _swap_stake(victim, winner, mine)
        victim.experience -= victim.experience * EXP_LOSS_PERCENT // 100
        stats(victim)["losses"] += 1
        stats(winner)["wins"] += 1

        objectives.add(winner, "duel_wins", arena_ok=True)  # GLADIATORE
        stats(winner)["points"] += POINTS_PER_WIN
        DUELS.remove(d)
        announce(victim.srv, "fight.duel.won", winner=winner.name, loser=victim.name)
        return True
    return False


def no_quit(ch: Any) -> str | None:
    """Regola `quit_blocker`: durante una sfida dichiarata non si esce dal gioco."""
    return "fight.duel.no_quit" if active(ch) is not None else None


def update(srv: Any) -> None:
    """Il giro delle sfide: annuncia l'inizio e dichiara concluse senza vincitori quelle scadute."""
    expire_offers()
    t = now()
    for d in list(DUELS):
        if d.stage == 3 and not d.started and t >= d.start_at:
            d.started = True
            announce(srv, "fight.duel.started", a=d.challenger.name, b=d.challenged.name)
        elif d.stage == 3 and t >= d.end_at:
            DUELS.remove(d)
            announce(srv, "fight.duel.draw", a=d.challenger.name, b=d.challenged.name)


def remaining(d: Duel) -> tuple[str, int]:
    """Lo stato di una sfida confermata: `("preparation" | "running", secondi che mancano)`."""
    t = now()
    return ("running", int(d.end_at - t)) if d.started else ("preparation", int(d.start_at - t))


def ranking(srv: Any) -> list[Character]:
    """I giocatori connessi in classifica (almeno `RANKING_FROM` punti e una sfida), dal primo."""
    ranked = [c for c in _everyone_online(srv) if stats(c)["points"] >= RANKING_FROM and stats(c)["wins"] + stats(c)["losses"] > 0]
    return sorted(ranked, key=lambda c: -stats(c)["points"])
