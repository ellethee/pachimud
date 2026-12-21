"""`Group.List` (di PachiMud: lo standard IRE non ha il gruppo): chi e' nel gruppo del personaggio, anche in un'altra stanza.

`{leader, members: [{id, name, class, level, hp, maxhp, mp, maxmp, ep, maxep, here, leader}]}`; fuori da un gruppo `{members: []}`.
`id` e' lo stesso numero che la stessa creatura ha in `Char.Items` e in `Combat.Status`; `here` e' vero se e' nella stanza del personaggio."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .ids import thing_id

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.server.player import Player


def member_row(member: Creature, me: Creature, leader: Creature) -> dict[str, Any]:
    """La riga di un membro del gruppo."""
    return {
        "id": thing_id(member), "name": member.name, "class": member.class_id or "", "level": member.level,
        "hp": member.hit_points_current, "maxhp": member.hit_points_max, "mp": member.mana_current, "maxmp": member.mana_max,
        "ep": member.move_current, "maxep": member.move_max, "here": member.room is me.room, "leader": member is leader,
    }


def group_list(player: Player) -> dict[str, Any]:
    """`Group.List` del personaggio: il capo (chi guida, o chi si segue) e i seguaci raggruppati vivi."""
    me = player.character
    if not me.grouped:
        return {"members": []}
    leader = me.following if me.following and me.following.grouped else me
    members = [m for m in (leader, *leader.followers) if m.grouped and not m.is_dead]
    if me not in members:
        members.append(me)
    return {"leader": leader.name, "members": [member_row(m, me, leader) for m in members]}
