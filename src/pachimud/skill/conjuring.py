"""Evocazioni con componenti: conjure elemental, golem, animate dead.

I mob evocati (e i loro vnum) sono contenuto delle zone: elementali 10-13, golem 38, zombie 100, servitori 40-43 (questi
ultimi sono magie in YAML con l'effetto `summon`, vedi `skill/summoning.py`); se il mondo non li definisce la magia fallisce.
Le pietre del `conjure elemental` sono gli oggetti 5233 (fuoco), 5230 (acqua), 5243 (aria), 5239 (terra)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.classes.abilities import defined_classes
from pachimud.character.enums import Sex
from pachimud.character.equipment import apply_item, flags, unapply_item
from pachimud.character.saving import max_level
from pachimud.common.helpers.dice import roll
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.skill.handlers import CAST_WORD, object_handler, spell_handler
from pachimud.skill.summoning import adopt

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.mob.mob import Mob
    from pachimud.object.object import Object
    from pachimud.skill.schema.loader_skill import LoaderSkill

ELEMENTALS = {"fire": (10, 5233), "water": (11, 5230), "air": (12, 5243), "earth": (13, 5239)}
"""Tipo di elementale -> (vnum del mob, vnum della pietra da sacrificare)."""
GOLEM_VNUM = 38
ZOMBIE_VNUM = 100
_GOLEM_PIECES = (("HEAD", P.HEAD, 1), ("FEET", P.FEET, 1), ("BODY", P.BODY, 3), ("LEGS", P.LEGS, 2), ("ARMS", P.ARMS, 2),
                 ("HANDS", P.HANDS, 1))
"""I sei pezzi di armatura del golem: flag di indosso, posizione e moltiplicatore della CA nella somma."""


def _say(skill: LoaderSkill, who: Creature, key: str, **params: str) -> None:
    who.message(who.t(f"skill:{skill.skill_id}.{key}", **params))


def no_summon(skill: LoaderSkill, caster: Creature) -> bool:
    """Una stanza `NO_SUMMON` o `TUNNEL` non permette evocazioni (avvisa chi lancia)."""
    room_flags = {f.upper() for f in getattr(caster.room, "flags", ())}
    if "NO_SUMMON" in room_flags:
        _say(skill, caster, "no_summon")
    elif "TUNNEL" in room_flags:
        _say(skill, caster, "tunnel")
    else:
        return False
    return True


def _new_mob(caster: Creature, vnum: int) -> Mob | None:
    manager = getattr(caster.srv, "mob_manager", None)
    return manager.get_new_instance(vnum) if manager else None


@spell_handler("conjure_elemental")
def conjure_elemental(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`cast 'conjure elemental' fire|water|air|earth` con la pietra
    giusta in mano; la pietra esplode e l'elementale esce dal fumo e segue chi lancia (affascinato per 20 tick)."""
    if no_summon(skill, caster):
        return
    kind = ELEMENTALS.get(CAST_WORD.get().lower())
    if kind is None:
        _say(skill, caster, "no_type")
        return
    mob_vnum, stone_vnum = kind
    sac = caster.equipped.get(P.HOLD)
    if sac is None:
        _say(skill, caster, "no_stone")
        return
    unapply_item(caster, P.HOLD)  # la pietra torna nello zaino anche se e' quella sbagliata
    del caster.equipped[P.HOLD]
    caster.inventory.append(sac)
    if sac.vnum != stone_vnum:
        _say(skill, caster, "wrong_item")
        return
    elemental = _new_mob(caster, mob_vnum)
    if elemental is None:
        _say(skill, caster, "no_type")
        return
    caster.qrm(to_me=f"skill:{skill.skill_id}.smoke.you", to_room=f"skill:{skill.skill_id}.smoke.room")
    caster.qrm(to_me=f"skill:{skill.skill_id}.bang.you", to_room=f"skill:{skill.skill_id}.bang.room",
               params={"object": sac.short_description})
    caster.inventory.remove(sac)
    elemental.move_to_room(caster.room.vnum)
    caster.room.echo(f"skill:{skill.skill_id}.emerges", exclude=[caster, elemental], actor=elemental, player=elemental.name)
    adopt(skill.skill_id, caster, elemental, 20)


def _golem_pieces(caster: Creature) -> dict[P, Object] | None:
    """I sei pezzi d'armatura a terra (uno per parte del corpo), o `None` se ne manca qualcuno."""
    found: dict[P, Object] = {}
    for obj in caster.room.objects_present:
        if obj.proto.object_type != "ARMOR":
            continue
        for flag, pos, _ in _GOLEM_PIECES:
            if flag in flags(obj) and pos not in found:
                found[pos] = obj
                break
    return found if len(found) == len(_GOLEM_PIECES) else None


@spell_handler("golem")
def golem(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Elmo, giaco, gambali, maniche, guanti e stivali a terra diventano un golem che segue chi lancia; CA,
    punti ferita e livello dipendono dall'armatura (`armor / 6`), e gli `affects` dei pezzi passano al golem."""
    if no_summon(skill, caster):
        return
    pieces = _golem_pieces(caster)
    if pieces is None:
        _say(skill, caster, "pieces")
        return
    mob = _new_mob(caster, GOLEM_VNUM)
    if mob is None:
        _say(skill, caster, "pieces")
        return
    armor = sum(pieces[pos].armor_class * mult for _, pos, mult in _GOLEM_PIECES)
    mob.move_to_room(caster.room.vnum)
    mob.affect_mods["golem"] = {"ac": -armor}
    mob.hit_points_max = mob.hit_points_current = roll(armor // 6, 10) + max_level(caster)
    mob.level = armor // 6
    mob.class_id = next((cid for cid, cls in defined_classes(caster).items() if "golem_body" in cls.abilities), "")
    mob.experience = 0
    if mob.level > 10:
        mob.attacks += 0.5
    for pos, piece in pieces.items():
        apply_item(mob, pos, piece)  # gli effetti dei pezzi restano al golem per sempre
        caster.room.objects_present.remove(piece)
    caster.qrm(to_me=f"skill:{skill.skill_id}.wave.you", to_room=f"skill:{skill.skill_id}.wave.room")
    caster.qrm(to_me=f"skill:{skill.skill_id}.together.you", to_room=f"skill:{skill.skill_id}.together.room",
               params={"target": mob.name})
    adopt(skill.skill_id, caster, mob, 10**6, limit=False)  # seguace affascinato senza scadenza, anche oltre il limite


@object_handler("animate_dead")
def animate_dead(skill: LoaderSkill, caster: Creature, corpse: Object, level: int) -> None:
    """Un cadavere a terra diventa uno zombie che segue chi lancia; prende i
    suoi oggetti e ha `max(livello/2, 5)d8` punti ferita, a meta' all'inizio."""
    if no_summon(skill, caster):
        return
    if not corpse.is_corpse:
        _say(skill, caster, "not_corpse")
        return
    mob = _new_mob(caster, ZOMBIE_VNUM)
    if mob is None:
        _say(skill, caster, "fails")
        return
    caster.room.objects_present.remove(corpse)
    mob.move_to_room(caster.room.vnum)
    caster.qrm(to_me=f"skill:{skill.skill_id}.you", to_room=f"skill:{skill.skill_id}.room")
    caster.room.echo(f"skill:{skill.skill_id}.rises", exclude=[caster, mob], actor=mob, player=mob.name)
    adopt(skill.skill_id, caster, mob, 10**6)
    mob.experience = 0
    mob.inventory.extend(corpse.contents)
    corpse.contents.clear()
    mob.long_description = caster.t(f"skill:{skill.skill_id}.long", object=corpse.short_description)
    mob.hit_points_max = roll(max(level // 2, 5), 8)
    mob.hit_points_current = mob.hit_points_max // 2
    mob.sex = Sex.NEUTRAL
    mob.race_id = "zombie"
    mob.class_id = caster.class_id
