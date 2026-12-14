"""`objectives` (`obiettivi`): gli obiettivi di profilo (manuale del giocatore 12.2, p. 250): l'elenco col proprio avanzamento e il
confronto con un altro giocatore connesso. Le regole stanno in `objectives/`; `rari` e `classifica` non ci sono ancora."""

from __future__ import annotations

from typing import Any

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.objectives import OBJECTIVES
from pachimud.objectives import service as svc

from .registry import command

GROUP = "objectives"
GROUP_DESCRIPTION = "Obiettivi di profilo"
P = f"commands.{GROUP}.objectives"  # il file e' commands/objectives/objectives.yaml (radice `objectives:`)


def _state(ch: Character, account: Any, obj: Any) -> str:
    """Lo stato di un obiettivo come testo: `completato`, `avanzamento/traguardo` o solo il conteggio."""
    done = obj.id in svc.data(account)["done"]
    if done:
        return ch.t(f"{P}.done")
    cur = svc.value(account, obj)
    if obj.counter is None:
        return ch.t(f"{P}.not_tracked")
    return ch.t(f"{P}.progress", value=cur, target=obj.target if obj.target is not None else "?")


@command("objectives")
def objectives_cmd(character: Creature, *words: str) -> None:
    """Gli obiettivi del tuo profilo di gioco e a che punto sei; con un nome li confronti con un altro giocatore connesso.
    usage: objectives [pg]
    """
    ch = character
    if not isinstance(ch, Character) or ch.player is None or (account := svc.account_of(ch)) is None:
        return
    if words and words[0].lower() in ("rari", "rare", "classifica", "ranking"):
        ch.message(ch.t(f"{P}.unavailable"))
        return
    other = None
    if words:
        online = (p.character for p in getattr(ch.srv, "pcs", {}).values() if getattr(p, "character", None))
        other = next((c for c in online if c.name.lower().startswith(words[0].lower())), None)
        if other is None or svc.account_of(other) is None:
            ch.message(ch.t(f"{P}.nobody"))
            return
    done = len(svc.data(account)["done"])
    lines = [ch.t(f"{P}.header", done=done, total=len(OBJECTIVES), tracked=len(svc.tracked()))]
    for obj in OBJECTIVES:
        name = ch.t(f"objectives.items.{obj.id}.name")
        if other is None:
            lines += [f"{name}  [{_state(ch, account, obj)}]", f"  {ch.t(f'objectives.items.{obj.id}.desc')}"]
        else:
            lines.append(ch.t(f"{P}.compare", name=name, mine=_state(ch, account, obj), theirs=_state(ch, svc.account_of(other), obj), other=other.name))
    ch.tell(*lines)
