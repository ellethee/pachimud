"""Seguaci e fascino."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.creature import is_mob
from pachimud.character.race.enums import ResistanceFlags
from pachimud.character.race.kinds import is_kind
from pachimud.character.enums import Position
from pachimud.character.classes.abilities import only_ability
from pachimud.character.saving import is_immortal_mob, max_level, saves_spell
from pachimud.config.balance import balance
from pachimud.fight.combat import flee, set_fighting, stop_fighting, tables
from pachimud.fight.hatred import add_hated
from pachimud.fight.immunity import resist_flags, weapon_immunity
from random import randint
from pachimud.skill.effects import _living_humanoid
from pachimud.skill.effects import apply_affect

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill

CHARM = "CHARM"
"""Nome dell'effetto `AFF_CHARM` in `Creature.affects`."""


def circle_follow(ch: Creature, victim: Creature) -> bool:
    """`circle_follow`: `ch` e' tra i capi di `victim` (seguirlo farebbe un giro)."""
    k: Creature | None = victim
    while k is not None:
        if k is ch:
            return True
        k = k.following
    return False


def charm_duration(caster: Creature, divisor: int | None = None) -> int:
    """Tick di fascino (`follow_time`): `follow_ticks * carisma / divisore`, dove il divisore e' `follow_charisma` o, per le piante,
    l'Intelligenza della vittima (`divisor`); senza carisma (o senza Intelligenza) `follow_ticks * follow_fallback`."""
    rules = balance.skills
    fallback = rules.follow_ticks * rules.follow_fallback
    if divisor is not None:
        return rules.follow_ticks * caster.charisma // divisor if divisor else fallback
    return rules.follow_ticks * caster.charisma // rules.follow_charisma if caster.charisma else fallback


def too_many_followers(ch: Creature) -> bool:
    """`too_many_followers`: i seguaci affascinati sono gia' quanti ne permette il Carisma."""
    charmed = sum(1 for f in ch.followers if f.is_affected(CHARM))
    return charmed >= tables(ch).followers(ch.charisma)


def stop_follower(ch: Creature) -> None:
    """`stop_follower`: smette di seguire; se era affascinato, ci ripensa e l'effetto sparisce."""
    master = ch.following
    if master is None:
        return
    if ch.is_affected(CHARM):
        ch.affects.pop(CHARM, None)
        ch.affect_mods.pop(CHARM, None)
        ch.message(ch.t("magic.charm.broken.me", master=master.name))
        master.message(master.t("magic.charm.broken.master", target=ch.name))
        for other in ch.room.characters_present:
            if other is not ch and other is not master:
                other.message(other.t("magic.charm.broken.room", target=ch.name, master=master.name))
        master.followers.remove(ch)
        ch.following = None
        ch.grouped = False
    else:
        ch.unfollow()


def decharm(ch: Creature) -> None:
    """Finito il fascino smette di seguire, non e' piu' fermo e scappa dal vecchio padrone."""
    stop_follower(ch)
    if is_mob(ch) and "SENTINEL" in (f.upper() for f in ch.flags):
        ch.flags[:] = [f for f in ch.flags if f.upper() != "SENTINEL"]
    if ch.fighting is None and ch.is_mob:
        flee(ch)


def _fail(skill: LoaderSkill, caster: Creature, victim: Creature) -> None:
    """Chi ha solo classi con la capacita' `arcane` (mago, stregone) a volte la scampa; altrimenti la vittima resiste e,
    se e' un mob, odia chi ha lanciato e lo attacca (se dorme, una volta su due)."""

    if only_ability(caster, "arcane") and randint(1, 100) > skill.param("arcane_save"):
        return
    victim.message(victim.t(f"skill:{skill.skill_id}.resisted", caster=caster.name))
    if victim.is_mob:
        add_hated(victim, caster)
        if victim.fighting is None and victim.room is caster.room and (victim.position > Position.SLEEPING or randint(0, 1)):  # chi dorme una volta su due
            set_fighting(victim, caster)


def _wrong_kind(kind: str, victim: Creature) -> str | None:
    """La chiave del rifiuto se `victim` non va bene per l'incantesimo `kind`: `person` vuole un umanoide vivo, `monster` tutto tranne le piante, `veggie` solo le piante."""

    if kind == "monster":
        return "not_monster" if is_kind(victim, "veggie") else None
    if kind == "veggie":
        return None if is_kind(victim, "veggie") else "not_veggie"
    return None if _living_humanoid(victim) else "not_person"


def charm(skill: LoaderSkill, caster: Creature, victim: Creature, level: int, kind: str = "person") -> None:
    """Fascino su persone, mostri o vegetali, secondo `kind`: il bersaglio segue chi lancia
    per `follow_time` tick, se non ha troppi seguaci e non resiste (`level_margin` livelli sopra chi lancia: 10 per le piante, 3 per gli altri); chi e'
    immune al fascino o alle armi (`weapon_immunity`) resiste sempre."""

    def say(key: str, **params: str) -> None:
        caster.message(caster.t(f"skill:{skill.skill_id}.{key}", target=victim.name, **params))

    if victim is caster:
        say("self")
        return
    person = kind == "person"
    charmed = victim.is_affected(CHARM) or caster.is_affected(CHARM)
    if person and charmed:  # il fascino sulle persone fa tutto dentro "se nessuno dei due e' affascinato"; monster e veggie solo dopo i controlli sotto
        return
    if person and circle_follow(victim, caster):
        say("circle")
    elif (wrong := _wrong_kind(kind, victim)) is not None:
        say(wrong)
    elif max_level(victim) > max_level(caster) + skill.param("level_margin"):
        _fail(skill, caster, victim)
    elif too_many_followers(caster):
        say("too_many")
        caster.room.echo(f"skill:{skill.skill_id}.too_many.room", exclude=[caster], player=caster.name, target=victim.name)
    elif charmed:
        return
    elif not person and circle_follow(victim, caster):
        say("circle")
    elif _resists(victim, kind):
        _fail(skill, caster, victim)
    else:
        _enthrall(skill, caster, victim, kind)


def _resists(victim: Creature, kind: str) -> bool:
    """Se `victim` resiste al fascino: immune al fascino o alle armi, immortale (solo `monster`), oppure il tiro salvezza
    contro `para` riesce (fuori dai vulnerabili); i resistenti lo tirano due volte, e basta che una riesca."""
    if _immune(victim) or weapon_immunity(victim) >= 0 or (kind == "monster" and is_immortal_mob(victim)):
        return True
    if not _susceptible(victim) and saves_spell(victim, "para"):
        return True
    return _resistant(victim) and (saves_spell(victim, "para") or saves_spell(victim, "para"))  # due tiri: voluto, i resistenti hanno due possibilità


def _enthrall(skill: LoaderSkill, caster: Creature, victim: Creature, kind: str) -> None:
    """L'incantesimo riesce: `victim` smette di combattere con `caster`, lo segue e resta affascinato per una durata che
    dipende dal carisma (e, per i vegetali, dall'intelligenza della vittima)."""
    for a, b in ((victim, caster), (caster, victim)):
        if a.fighting is b:
            stop_fighting(a)
    if victim.following is not None:
        stop_follower(victim)
    victim.follow(caster)
    if kind == "veggie":  # durata: `follow_ticks * carisma / intelligenza della vittima`, senza bonus di allineamento
        duration = charm_duration(caster, victim.intelligence)
    else:
        duration = charm_duration(caster)
        if victim.alignment >= balance.alignment.good and caster.alignment >= balance.alignment.good:
            duration *= 2
        if victim.alignment <= balance.alignment.evil and caster.alignment <= balance.alignment.evil:
            duration += duration >> 1
    apply_affect(victim, CHARM, duration, {})
    victim.message(victim.t(f"skill:{skill.skill_id}.target", caster=caster.name))
    if kind != "veggie" and caster.is_mob and is_mob(victim):  # un mob che affascina toglie l'aggressivita' al seguace e lo ferma
        victim.flags[:] = [f for f in victim.flags if f.upper() != "AGGRESSIVE"] + ["sentinel"]


def _immune(victim: Creature) -> bool:
    """Immunita' al fascino: razza, prototipo ed effetti."""
    return ResistanceFlags.CHARM in resist_flags(victim, "immunity")


def _resistant(victim: Creature) -> bool:
    """Resistente al fascino."""
    return ResistanceFlags.CHARM in resist_flags(victim, "resistance")


def _susceptible(victim: Creature) -> bool:
    """Vulnerabile al fascino."""
    return ResistanceFlags.CHARM in resist_flags(victim, "vulnerability")


ANIMAL_FRIENDSHIP = "ANIMAL_FRIENDSHIP"
"""L'effetto che `animal friendship` mette a chi lancia (una volta ogni `cooldown` tick) e all'animale (`duration` tick, `CHARM`)."""


def animal_friendship(skill: LoaderSkill, caster: Creature, victim: Creature, level: int) -> None:
    """Un animale neutrale, con al massimo `4 * livello` punti ferita, segue chi lancia per `duration` tick
    (una volta ogni `cooldown`); perde `AGGRESSIVE` e diventa fermo."""

    def say(key: str, **params: str) -> None:
        caster.message(caster.t(f"skill:{skill.skill_id}.{key}", target=victim.name, **params))

    if caster.is_affected(ANIMAL_FRIENDSHIP):
        say("once_a_day")
    elif victim.alignment >= balance.alignment.good or victim.alignment <= balance.alignment.evil:
        say("only_neutral")
    elif not is_kind(victim, "animal"):
        say("only_animals")
    elif victim.hit_points_max > max_level(caster) * 4:
        say("too_strong")
    elif too_many_followers(caster):
        say("too_many")
        caster.room.echo(f"skill:{skill.skill_id}.too_many.room", exclude=[caster], player=caster.name, target=victim.name)
    elif _immune(victim) or saves_spell(victim, "spell"):
        say("ignores")
    else:
        if victim.following is not None:
            stop_follower(victim)
        victim.follow(caster)
        apply_affect(caster, ANIMAL_FRIENDSHIP, skill.param("cooldown"), {})
        apply_affect(victim, CHARM, skill.param("duration"), {})
        if is_mob(victim):
            victim.flags[:] = [f for f in victim.flags if f.upper() != "AGGRESSIVE"] + ["sentinel"]
