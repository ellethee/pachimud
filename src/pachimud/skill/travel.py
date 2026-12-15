"""Magie di spostamento: teleport, summon e word of recall.

Anche `portal`, `succor` e `astral walk`: il portale e la pergamena sono oggetti creati dal codice (`make_portal`,
`make_recall_scroll`), il piano astrale e' contenuto (stanza 2701).

shortcut: niente piani astrali ; il richiamo porta alla `hometown` del personaggio (la stanza d'ingresso in gioco) o alla `start_room` se manca."""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

from pachimud import objectives
from pachimud.character.enums import Position
from pachimud.character.preferences import is_on
from pachimud.character.saving import max_level, saves_spell
from pachimud.fight.combat import can_fight, everyone, set_fighting, set_wait, violence_pulses
from pachimud.object.object import make_portal, make_recall_scroll
from pachimud.zone.room.flag_helpers import room_has_flag
from pachimud.skill.effects import _group_mates
from pachimud.skill.handlers import spell_handler
from pachimud.zone.room.enums import SectorType
from pachimud.zone.room.room import can_see

if TYPE_CHECKING:
    from pachimud.zone.room.room import Room
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill

LOW_IMMORTAL = 51
_NO_TELEPORT = ("PRIVATE", "TUNNEL", "NO_SUMMON", "NO_MAGIC")


def _flags(room: Room) -> set[str]:
    return {f.upper() for f in getattr(room, "flags", ())}


def _say(skill: LoaderSkill, who: Creature, key: str, **params: str) -> None:
    who.message(who.t(f"skill:{skill.skill_id}.{key}", **params))


def _echo(skill: LoaderSkill, who: Creature, key: str) -> None:
    who.room.echo(f"skill:{skill.skill_id}.{key}", exclude=[who], actor=who, player=who.name)


@spell_handler("teleport")
def teleport(skill: LoaderSkill, caster: Creature, victim: Creature, level: int) -> None:
    """Chi lancia (o la vittima, se non si salva) finisce in una stanza a caso del mondo (non privata, tunnel,
    senza evocazioni o senza magia); in una stanza `DEATH` un mortale muore."""
    who = caster
    if victim is not caster:
        if saves_spell(victim, "spell"):
            _say(skill, caster, "no_effect")
            if victim.is_mob and victim.fighting is None:
                set_fighting(victim, caster)
            else:
                _say(skill, victim, "strange")
            return
        who = victim
    rooms = [r for r in who.srv.rooms.values() if not r.is_void and not _flags(r) & set(_NO_TELEPORT)]  # type: ignore[union-attr]
    if not rooms:
        _say(skill, who, "fails")
        return
    _echo(skill, who, "fade_out")
    destination = random.choice(rooms)
    who.move_to_room(destination.vnum)
    _echo(skill, who, "fade_in")
    objectives.add(caster, "teleports")  # MANIPOLATORE DEI QUANTI: conta per chi lancia, anche se sposta un altro


@spell_handler("word_of_recall")
def word_of_recall(skill: LoaderSkill, caster: Creature, victim: Creature, level: int) -> None:
    """Il giocatore torna alla stanza di partenza, non mentre combatte ne' in una stanza `NO_SUMMON`."""
    if victim.is_mob:
        return
    home = getattr(victim, "hometown", None) or getattr(getattr(victim.srv, "cfg", None), "start_room", None)
    destination = victim.srv.room(home) if home is not None else None  # type: ignore[union-attr]
    if destination is None or destination.is_void:
        _say(skill, victim, "lost")
    elif victim.fighting:
        _say(skill, caster, "fighting")
    elif "NO_SUMMON" in _flags(victim.room):
        _say(skill, victim, "blocked")
    else:
        _echo(skill, victim, "vanish")
        victim.move_to_room(destination.vnum)
        _echo(skill, victim, "appear")


def _find_world(caster: Creature, name: str) -> Creature | None:
    """La creatura con quel nome in tutto il mondo che chi lancia puo' vedere."""

    return next((c for c in everyone(caster.srv) if c.room is not None and not c.room.is_void and can_see(caster, c)
                 and any(k.startswith(name.lower()) for k in (c.name + " " + getattr(c, "keywords", "")).lower().split())), None)


@spell_handler("summon")
def summon(skill: LoaderSkill, caster: Creature, victim: Creature, level: int) -> None:
    """Porta qui chi e' lontano, se le due stanze lo permettono; un mostro troppo forte arriva senza i suoi
    oggetti, e contro un avversario valido serve un tiro salvezza fallito."""
    here = caster.room
    checks = (
        (_flags(here) & {"NO_SUMMON", "NO_MAGIC"}, "obstructs"), ("TUNNEL" in _flags(here), "no_room"),
        (getattr(here, "sector_type", None) in (SectorType.FLYING, SectorType.UNDERWATER), "blocked"),
        ("PEACEFUL" in _flags(here), "peaceful"),
        ("PEACEFUL" in _flags(victim.room), "defenses"), ("NO_SUMMON" in _flags(victim.room), "barred"),
        (max_level(victim) > LOW_IMMORTAL, "hand"), (victim.fighting is not None, "no_fix"),
        (getattr(caster.srv, "nosummon", False), "mist"),  # evocazioni spente dagli dei
        (room_has_flag(victim, "NO_SUMMONABLE"), "no_fix"),
    )
    for failed, key in checks:
        if failed:
            _say(skill, caster, key)
            return
    if victim is not caster and is_on(victim, "noconvoca"):  # `imposto noconvoca si`
        caster.message(caster.t("commands.misc.set.refuses_summon", target=victim.name))
        return
    if can_fight(caster, victim) and saves_spell(victim, "spell"):
        caster.message(caster.t(f"skill:{skill.skill_id}.failed", target=victim.name))
        victim.message(victim.t(f"skill:{skill.skill_id}.tried", player=caster.name))
        return
    if victim.is_mob and max_level(victim) > max_level(caster) + 3:
        caster.message(caster.t(f"skill:{skill.skill_id}.destroyed", target=victim.name))
        victim.inventory.clear()
        victim.equipped.clear()
    _echo_other = victim.room.echo
    _echo_other(f"skill:{skill.skill_id}.disappears", exclude=[victim], actor=victim, player=victim.name)
    victim.move_to_room(here.vnum)
    here.echo(f"skill:{skill.skill_id}.arrives", exclude=[victim], actor=victim, player=victim.name)
    victim.message(victim.t(f"skill:{skill.skill_id}.summoned", player=caster.name))
    if victim.is_mob and "AGGRESSIVE" in {f.upper() for f in victim.flags} and victim.position > Position.SLEEPING:  # type: ignore[attr-defined]
        set_fighting(victim, caster)
        set_fighting(caster, victim)
    set_wait(caster, violence_pulses(caster))


ASTRAL_ENTRANCE = 2701
"""La stanza d'ingresso del piano astrale: e' contenuto delle zone."""


@spell_handler("portal")
def portal(skill: LoaderSkill, caster: Creature, victim: Creature, level: int) -> None:
    """Un portale nebbioso nella stanza porta alla stanza di `victim` per `livello / 5` tick."""
    here, there = caster.room, victim.room
    if "TUNNEL" in _flags(here):
        _say(skill, caster, "no_room")
    elif _flags(here) & {"NO_SUMMON", "NO_MAGIC"} or "NO_SUMMON" in _flags(there):
        _say(skill, caster, "blocked")
    elif getattr(caster.srv, "noportal", False) or room_has_flag(victim, "NO_PORTAL"):
        _say(skill, caster, "forbidden")
    else:
        gate = make_portal(there.vnum, there.name, level // 5)
        here.objects_present.append(gate)
        caster.qrm(to_me=f"skill:{skill.skill_id}.opens", to_room=f"skill:{skill.skill_id}.opens.room")


@spell_handler("succor")
def succor(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Una pergamena di ritorno (`word of recall`) nello zaino."""
    scroll = make_recall_scroll()
    caster.inventory.append(scroll)
    caster.qrm(to_me=f"skill:{skill.skill_id}.you", to_room=f"skill:{skill.skill_id}.room", params={"object": scroll.short_description})


@spell_handler("astral_walk")
def astral_walk(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Chi lancia e il suo gruppo (se non combattono) passano nel piano astrale."""
    destination = caster.srv.room(ASTRAL_ENTRANCE)  # type: ignore[union-attr]
    if getattr(caster.srv, "noastral", False):
        _say(skill, caster, "shifting")
    elif "NO_ASTRAL" in _flags(caster.room) or destination is None or destination.is_void:
        _say(skill, caster, "no_reach")
    else:
        for who in [caster, *_group_mates(caster)]:
            if who.fighting is None and (not who.is_mob or who.grouped and caster.grouped):
                _echo(skill, who, "fade_out")
                who.move_to_room(ASTRAL_ENTRANCE)
                _echo(skill, who, "fade_in")
