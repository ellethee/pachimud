"""`Combat.Status` e `Combat.Share` (di PachiMud).

`Combat.Status`: `{active, target, enemies}`; `target` e' `{id, name, health_percent}` o `null`; `enemies` sono chi sta combattendo contro il personaggio
o il suo gruppo nella stanza, `{id, name, health_percent, target}` (`target`: l'`id` di chi stanno attaccando, omesso se nessuno).
`Combat.Share`: `{members: [{name, damage, percent}]}`, il danno fatto dai giocatori del gruppo (o dal solo personaggio) da quando
combattono, in ordine decrescente; vuoto fuori dal combattimento."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.fight.combat import group_members

from .ids import thing_id

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.server.player import Player


def health_percent(creature: Creature) -> int:
    """I punti ferita rimasti, da 0 a 100 (0 se non ne ha)."""
    return max(0, min(100, 100 * creature.hit_points_current // creature.hit_points_max)) if creature.hit_points_max > 0 else 0


def _row(creature: Creature) -> dict[str, Any]:
    """`{id, name, health_percent}` di una creatura."""
    return {"id": thing_id(creature), "name": creature.name, "health_percent": health_percent(creature)}


def _side(me: Creature) -> list[Creature]:
    """Il personaggio e, se e' in un gruppo, i compagni che sono nella sua stanza."""
    members = group_members(me) if me.grouped else []
    return members if me in members else [me, *members]


def combat_status(player: Player) -> dict[str, Any]:
    """`Combat.Status` del personaggio."""
    me = player.character
    side = _side(me)
    foes = [m for m in me.room.characters_present if m.fighting in side and m not in side]
    foes += [m.fighting for m in side if m.fighting is not None and m.fighting not in foes and m.fighting not in side]
    enemies = [{**_row(f), **({"target": thing_id(f.fighting)} if f.fighting is not None else {})} for f in foes]
    return {"active": me.fighting is not None or bool(foes), "target": _row(me.fighting) if me.fighting is not None else None, "enemies": enemies}


def record_damage(ch: Creature, amount: int) -> None:
    """Somma `amount` al danno che il giocatore di `ch` ha fatto in questo combattimento (da `fight.combat.damage`); solo per chi ha un client GMCP."""
    player = getattr(ch, "player", None)
    if amount > 0 and player is not None and getattr(player, "gmcp_supports", None):
        player.gmcp_damage[ch.name] = player.gmcp_damage.get(ch.name, 0) + amount


def end_round(player: Player) -> None:
    """Il combattimento e' finito (per il personaggio e per il suo gruppo): il prossimo parte da zero."""
    me = player.character
    if me.fighting is None and not any(m.fighting for m in _side(me)):
        player.gmcp_damage.clear()


def combat_share(player: Player) -> dict[str, Any]:
    """`Combat.Share`: la quota di danno di ogni giocatore del gruppo, in percentuale."""
    shares = {m.name: p.gmcp_damage.get(m.name, 0) for m in _side(player.character) if (p := getattr(m, "player", None)) is not None}
    total = sum(shares.values())
    members = [{"name": n, "damage": d, "percent": 100 * d // total} for n, d in sorted(shares.items(), key=lambda kv: -kv[1]) if d] if total else []
    return {"members": members}
