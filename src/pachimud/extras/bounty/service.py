"""Taglie e cacciatori di taglie (manuale del giocatore 9.6, p. 158).

Chi uccide un mob `PROTECTED` finisce nella lista nera: gli viene assegnato un cacciatore (un mob con la spec
`cacciatore_di_taglie`, tra quelli del catalogo, il piu' vicino al livello della vittima) e sul personaggio pende una taglia.
Il cacciatore lo cerca finche' non lo trova. La taglia sparisce se il ricercato uccide il cacciatore, se il cacciatore uccide lui,
o pagandola (`ransom`); gli altri cacciatori continuano. Un personaggio risponde di quello che fanno i suoi seguaci (un mercenario
che uccide un protetto fa ricadere la taglia sul padrone), ma solo il ricercato stesso puo' togliersi il cacciatore di dosso.
Chi uccide un cacciatore senza essere ricercato da lui attira un nuovo cacciatore.

Ambiguita' del manuale, risolte con le costanti qui sotto: l'importo della taglia e il «piccolo obolo» di `hunters` non sono dati."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud import objectives
from pachimud.character.character import Character
from pachimud.fight.combat import everyone, has_flag
from pachimud.fight.responsible import responsible, vanish

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

HUNTER_SPEC = "cacciatore_di_taglie"
"""Nome (snake_case) della spec dei cacciatori."""
BOUNTY_PER_LEVEL = 1000
"""Monete di taglia per livello della vittima (il manuale dice solo che piu' e' grave il crimine, piu' e' alta). shortcut: lineare."""
SEARCH_DEPTH = 3000
"""Stanze che un cacciatore esplora cercando il ricercato."""
HUNTERS_FEE = 100
"""L'obolo per sapere chi e' sulle proprie tracce (non quantificato dal manuale)."""
REVENGE_LEVEL = 20
"""Livello minimo della taglia con cui i colleghi vendicano un cacciatore ucciso senza motivo."""


def state(ch: Character) -> dict[str, Any]:
    """Lo stato delle taglie del personaggio, creato se manca."""
    data = ch.ext["bounty"].data
    data.setdefault("hunters", [])
    data.setdefault("cleared", 0)
    return data


def total(ch: Character) -> int:
    """La somma delle taglie che pendono su `ch`."""
    return sum(e["amount"] for e in state(ch)["hunters"])


def _pick_hunter(srv: Any, level: int) -> int | None:
    """Il vnum del prototipo di cacciatore col livello piu' vicino a `level`, se ce n'e' uno."""
    protos = [p for p in srv.mob_manager.mobs_protos.values() if getattr(p, "spec", None) == HUNTER_SPEC]
    return min(protos, key=lambda p: (abs(p.level - level), p.vnum)).vnum if protos else None


def spawn_hunter(ch: Character, entry: dict[str, Any]) -> Any | None:
    """Mette in gioco il cacciatore di `entry` nella stanza iniziale e lo lega al ricercato; `None` se non si puo'."""
    srv: Any = ch.srv
    mob = srv.mob_manager.get_new_instance(entry["vnum"]) if srv else None
    if mob is None:
        return None
    mob.ext["bounty_target"], mob.ext["bounty_id"] = ch.name, entry["id"]
    mob.silent_move = True
    try:
        srv.room(srv.start_room).enter(mob)
    finally:
        mob.silent_move = False
    return mob


def add_bounty(ch: Character, level: int, victim_name: str) -> dict[str, Any] | None:
    """Assegna a `ch` un cacciatore per un crimine di livello `level`; `None` se il catalogo non ha cacciatori."""
    srv: Any = ch.srv
    vnum = _pick_hunter(srv, level) if srv else None
    if vnum is None:
        return None
    entries = state(ch)["hunters"]
    entry = {"id": max((e["id"] for e in entries), default=0) + 1, "vnum": vnum, "amount": max(level, 1) * BOUNTY_PER_LEVEL, "victim": victim_name}
    entries.append(entry)
    hunter = spawn_hunter(ch, entry)
    ch.message(ch.t("fight.bounty.assigned", hunter=hunter.name if hunter else str(vnum), amount=entry["amount"]))
    return entry


def hunters_of(ch: Character) -> list[Any]:
    """I cacciatori vivi che danno la caccia a `ch`."""

    return [m for m in everyone(ch.srv) if getattr(m, "ext", {}).get("bounty_target") == ch.name and not m.is_dead]


def clear(ch: Character, entry: dict[str, Any], *, by_kill: bool = False) -> None:
    """Toglie la taglia `entry` e fa sparire il suo cacciatore; `by_kill`: l'ha tolta il ricercato uccidendolo (la conta)."""
    state(ch)["hunters"].remove(entry)
    for mob in hunters_of(ch):
        if mob.ext.get("bounty_id") == entry["id"]:
            vanish(mob)

    objectives.add(ch, "bounties_cleared")  # MANIGOLDO SERIALE: cancella una taglia (in qualunque modo)
    if by_kill:
        state(ch)["cleared"] += 1


def pay(ch: Character) -> int:
    """Il riscatto: se `ch` ha il denaro paga tutte le taglie e le toglie; ritorna il pagato (0 se non c'e' nulla o non basta)."""
    due = total(ch)
    if due == 0 or ch.gold < due:
        return 0
    ch.gold -= due
    for entry in list(state(ch)["hunters"]):
        clear(ch, entry)
    return due


def respawn_hunters(ch: Character) -> None:
    """All'ingresso in gioco ogni taglia che pende rimette in campo il suo cacciatore (i mob non si salvano)."""
    alive = {m.ext.get("bounty_id") for m in hunters_of(ch)}
    for entry in state(ch)["hunters"]:
        if entry["id"] not in alive:
            spawn_hunter(ch, entry)


def has_entry(mob: Any, ch: Character) -> bool:
    """La taglia di `mob` su `ch` esiste ancora."""
    return any(e["id"] == mob.ext.get("bounty_id") for e in state(ch)["hunters"])


def on_kill(killer: Any, victim: Any) -> None:
    """Un mob e' morto per mano di `killer`: un protetto fa assegnare un cacciatore; uccidere il proprio cacciatore toglie quella
    taglia (solo di persona), uccidere un altro cacciatore attira i colleghi."""

    who = responsible(killer)
    if who is None:
        return
    if has_flag(victim, "PROTECTED"):
        add_bounty(who, max(victim.levels.values(), default=victim.level), victim.name)
        return
    if getattr(victim, "spec", None) != HUNTER_SPEC:
        return
    if victim.ext.get("bounty_target") == who.name:
        entry = next((e for e in state(who)["hunters"] if e["id"] == victim.ext.get("bounty_id")), None)
        if entry is not None and killer is who:
            clear(who, entry, by_kill=True)
    else:
        add_bounty(who, max(victim.level, REVENGE_LEVEL), victim.name)


def on_death(victim: Any, killer: Any) -> None:
    """Un ricercato ucciso dal suo cacciatore: la taglia di quel cacciatore sparisce (gli altri continuano)."""
    if not isinstance(victim, Character) or killer is None or getattr(killer, "ext", {}).get("bounty_target") != victim.name:
        return
    entry = next((e for e in state(victim)["hunters"] if e["id"] == getattr(killer, "ext", {}).get("bounty_id")), None)
    if entry is not None:  # il cacciatore ha finito: se ne va da solo al prossimo giro (`has_entry`)
        state(victim)["hunters"].remove(entry)
