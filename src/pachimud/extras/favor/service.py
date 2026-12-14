"""Le regole del favore divino (`docs/favori.md`): chi serve chi, come il favore sale e scende, quali doni scattano.

Scelte dove il progetto non e' stato dato: favore da -1000 a +1000 (0 alla scelta), l'offerta vale `costo/100` (1..20, il doppio per i tipi
graditi) e si puo' fare ogni 10 minuti, -1 favore a ogni ora-mud verso 0, uccidere un nemico +2 e un alleato -5."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from pachimud.api import apply_affect
from pachimud.extras.favor.schema import Deity
from pachimud.fight.responsible import responsible

if TYPE_CHECKING:
    from pachimud.character.character import Character

LIMIT = 1000
"""Il favore sta tra `-LIMIT` e `+LIMIT`."""
OFFER_WAIT = 600
"""Secondi tra due offerte dello stesso personaggio."""
OFFER_MAX = 20
"""Favore massimo di una sola offerta (prima del raddoppio)."""
KILL_ENEMY = 2
KILL_ALLY = -5
"""Variazione del favore per un nemico e per un alleato della divinita' uccisi."""
ALIGN_BAND = 350
"""Un mob e' «buono» da questo allineamento in su, «malvagio» da questo in giu'."""


def deities(srv: Any) -> dict[str, Deity]:
    """Le divinita' caricate, per id (nello `ZoneManager`, create al primo uso)."""
    return srv.zone_manager.rooms.ext.setdefault("favor", {})


def deity_of(ch: Character) -> Deity | None:
    """La divinita' servita da `ch`, se c'e' ed esiste ancora."""
    return deities(ch.srv).get(ch.ext["favor"].deity) if ch.srv else None


def favor_of(ch: Character) -> int:
    """Il favore di `ch` (0 senza divinita')."""
    return ch.ext["favor"].favor if ch.ext["favor"].deity else 0


def change(ch: Character, amount: int) -> int:
    """Cambia il favore di `ch` (senza divinita' non fa nulla), nei limiti; ritorna la variazione effettiva."""
    row = ch.ext["favor"]
    if not row.deity:
        return 0
    new = max(-LIMIT, min(LIMIT, row.favor + amount))
    done, row.favor = new - row.favor, new
    return done


def allowed(ch: Character, deity: Deity) -> bool:
    """L'allineamento di `ch` rientra nei limiti della divinita' (per sceglierla)."""
    return (deity.min_alignment is None or ch.alignment >= deity.min_alignment) and (deity.max_alignment is None or ch.alignment <= deity.max_alignment)


def choose(ch: Character, deity: Deity | None) -> None:
    """`ch` serve `deity` (o nessuna): il favore riparte da 0."""
    row = ch.ext["favor"]
    row.deity, row.favor = (deity.id if deity else ""), 0


def offer_value(item: Any, deity: Deity) -> int:
    """Favore di un'offerta: `costo/100` tra 1 e `OFFER_MAX`, doppio per un tipo gradito."""
    value = max(1, min(OFFER_MAX, item.cost // 100))
    return value * 2 if item.proto.object_type in deity.liked else value


def wait_left(ch: Character, now: float | None = None) -> int:
    """Secondi che mancano alla prossima offerta (0 se si puo' fare)."""
    return max(0, int(ch.ext["favor"].offered_at + OFFER_WAIT - (time.time() if now is None else now)))


def gifts_for(ch: Character) -> list[Any]:
    """I doni e le maledizioni che scattano al favore attuale: positivi se `favor >= soglia`, negativi se `favor <= soglia`."""
    deity, favor = deity_of(ch), favor_of(ch)
    if deity is None:
        return []
    return [g for g in deity.gifts if (g.favor > 0 and favor >= g.favor) or (g.favor < 0 and favor <= g.favor)]


def invoke(ch: Character) -> list[Any]:
    """Applica a `ch` i doni (e le maledizioni) a cui ha diritto; ritorna quelli applicati."""
    gifts = gifts_for(ch)
    for gift in gifts:
        apply_affect(ch, gift.affect, gift.duration, dict(gift.mods))
    return gifts


def _band(alignment: int) -> int:
    """`1` buono, `-1` malvagio, `0` neutrale."""
    return 1 if alignment >= ALIGN_BAND else -1 if alignment <= -ALIGN_BAND else 0


def kill_delta(deity: Deity, victim: Any) -> int:
    """Quanto cambia il favore per aver ucciso `victim`: i nemici dichiarati o di allineamento opposto, gli alleati dichiarati o dello stesso."""
    sides = {"good": 1, "evil": -1, "neutral": 0}[deity.alignment]
    mob_band, vnum = _band(victim.alignment), getattr(victim, "vnum", None)
    if vnum in deity.allies or (sides and mob_band == sides):
        return KILL_ALLY
    if vnum in deity.enemies or (sides and mob_band == -sides):
        return KILL_ENEMY
    return 0


def on_kill(killer: Any, victim: Any) -> None:
    """Un mob e' morto per mano di `killer`: il favore di chi ne risponde cambia secondo la sua divinita'."""
    who = responsible(killer)
    if who is None or not getattr(victim, "is_mob", False) or (deity := deity_of(who)) is None:
        return
    if delta := kill_delta(deity, victim):
        change(who, delta)
        if side := {"good": 1, "evil": -1, "neutral": 0}[deity.alignment]:
            who.alignment = max(-LIMIT, min(LIMIT, who.alignment + side * deity.drift * (1 if delta > 0 else -1)))


def hour(srv: Any) -> None:
    """Un'ora-mud: il favore di chi e' collegato si avvicina di 1 a zero."""
    for player in list(srv.pcs.values()):
        ch = getattr(player, "character", None)
        if ch is not None and (favor := favor_of(ch)):
            change(ch, -1 if favor > 0 else 1)
