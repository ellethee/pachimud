"""Evocazione di mob: l'effetto `summon` dei dati.

L'effetto sta in `effects:` di una magia: `mobs` (vnum tra cui scegliere a caso) o `mob_range` ([primo, ultimo]), `count`,
`outdoors` (solo all'aperto), `cooldown` (`{name, ticks}`: l'effetto che resta a chi lancia), `charm` (`follow_time`,
`charisma`, `permanent` o `duration` fissa), `zero_experience`. I mob (e i loro vnum) sono contenuto: se la zona non li definisce l'evocazione fallisce."""

from __future__ import annotations

import random
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pachimud.character.saving import is_immortal
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.skill.effects import apply_affect
from pachimud.skill.followers import CHARM, stop_follower, too_many_followers
from pachimud.zone.room.room import is_outside
from pachimud.mob.extract import extract_mob
from pachimud.skill.polymorph import load_forms

if TYPE_CHECKING:
    from pachimud.mob.mob import Mob
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill


def _pick(effect: dict[str, Any], level: int) -> int | None:
    """Il vnum da evocare: a livelli (`by_level: [[massimo, vnum]...]`), in un intervallo o da un elenco."""
    if "by_level" in effect:
        return next((vnum for top, vnum in effect["by_level"] if level <= top), effect["by_level"][-1][1])
    if "mob_range" in effect:
        first, last = effect["mob_range"]
        return random.randint(first, last)
    return random.choice(effect["mobs"]) if effect.get("mobs") else None


def referenced_mob_vnums(roots: list[Path] | None = None) -> set[int]:
    """I vnum dei mob che i dati e il codice evocano: l'effetto `summon` delle skill (`mobs`, `mob_range`, `by_level`), gli
    elementali, il golem, lo zombie e le forme di `polymorph self`. Servono nei prototipi (zona `summons` di serie)."""
    from pachimud.skill.conjuring import ELEMENTALS, GOLEM_VNUM, ZOMBIE_VNUM  # in funzione: rompe un ciclo di import

    roots = roots or [PACKAGED_DEFINITIONS]
    vnums = {mob for mob, _ in ELEMENTALS.values()} | {GOLEM_VNUM, ZOMBIE_VNUM} | {f["vnum"] for f in load_forms(roots)}
    for root in roots:
        for path in sorted((root / "skills").glob("*.yaml")):
            for effect in (load_yaml(path, dict).get("effects") or []):
                if effect.get("type") != "summon":
                    continue
                vnums.update(effect.get("mobs") or [])
                if "mob_range" in effect:
                    vnums.update(range(effect["mob_range"][0], effect["mob_range"][1] + 1))
                vnums.update(vnum for _, vnum in effect.get("by_level") or [])
    return vnums


def _duration(effect: dict[str, Any], caster: Creature) -> int:
    if "duration" in effect:  # i servitori elementali: 24 tick per un giocatore
        return 10**6 if caster.is_mob and not caster.following else effect["duration"]
    kind = effect.get("charm", "follow_time")
    if kind == "permanent":
        return 10**6
    if kind == "charisma":
        return caster.charisma
    return 24 * caster.charisma // 11 if caster.charisma else 24 * 18  # `follow_time`


def adopt(skill_id: str, caster: Creature, mob: Mob, duration: int, limit: bool = True) -> bool:
    """Il mob evocato segue `caster`, affascinato per `duration` tick; se i seguaci sono gia' troppi rifiuta (`refuses` e
    `refuses.room` della magia) e ritorna `False`. `limit=False`: nessun limite di seguaci (il golem)."""
    if limit and too_many_followers(caster):
        caster.message(caster.t(f"skill:{skill_id}.refuses", target=mob.name))
        caster.room.echo(f"skill:{skill_id}.refuses.room", exclude=[caster], actor=caster, player=caster.name, target=mob.name)

        extract_mob(mob)  # niente mob evocato orfano e permanente
        return False
    if mob.following is not None:
        stop_follower(mob)
    mob.follow(caster)
    apply_affect(mob, CHARM, duration, {})
    return True


def summon(skill: LoaderSkill, effect: dict[str, Any], caster: Creature, level: int) -> None:
    """Evoca `count` mob che seguono chi lancia (affascinati per un po'); senza posto o senza il mob nei dati, fallisce."""
    def say(key: str, **p: str) -> None:
        caster.message(caster.t(f"skill:{skill.skill_id}.{key}", **p))

    flags = {f.upper() for f in getattr(caster.room, "flags", ())}
    cooldown = effect.get("cooldown")
    if "TUNNEL" in flags:
        say("tunnel")
        return
    if effect.get("outdoors") and not is_outside(caster.room) and not is_immortal(caster):
        say("outdoors")
        return
    if cooldown and cooldown["name"] in caster.affects:
        say("cooldown")
        return
    manager = getattr(caster.srv, "mob_manager", None)
    made = 0
    for _ in range(effect.get("count", 1)):
        vnum = _pick(effect, level)
        mob = manager.get_new_instance(vnum) if manager and vnum is not None else None
        if mob is None:
            continue
        made += 1
        mob.move_to_room(caster.room.vnum)
        mob.flags[:] = [f for f in mob.flags if f.upper() != "AGGRESSIVE"]
        if "SENTINEL" not in {f.upper() for f in mob.flags}:
            mob.flags.append("sentinel")
        if effect.get("zero_experience"):
            mob.experience = 0
        caster.room.echo(f"skill:{skill.skill_id}.arrives", exclude=[mob], actor=mob, player=mob.name)
        adopt(skill.skill_id, caster, mob, _duration(effect, caster))
    if not made:
        say("failed")
        return
    caster.qrm(to_me=f"skill:{skill.skill_id}.you", to_room=f"skill:{skill.skill_id}.room")
    if cooldown:
        apply_affect(caster, cooldown["name"], cooldown["ticks"], cooldown.get("mods", {}))
