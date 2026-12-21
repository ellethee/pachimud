"""Gli incantesimi di necromanzia che usano le anime: preleva anima (e maggiore), assorbi anime (e
maggiore), banchetto nero, riposo inviolato. I testi stanno nei file YAML delle magie (`messages`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.api import object_handler, roll, spell_handler, tell as _tell
from pachimud.character.enums import Position
from pachimud.character.race.kinds import is_kind
from pachimud.config.balance import balance as core_balance
from pachimud.extras.necromancer.balance import balance
from pachimud.extras.necromancer.souls import gain_souls, souls_max, souls_of, spend_souls
from pachimud.skill.effects import _group_mates
from pachimud import objectives

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object
    from pachimud.skill.schema.loader_skill import LoaderSkill

def has_soul(corpse: Object) -> bool:
    """Il cadavere ha ancora un'anima da prelevare: e' un cadavere, non e' gia' stato spogliato, non e' di un non morto."""
    kinds = corpse.state.get("kinds", ())
    return corpse.is_corpse and not corpse.state.get("soul_taken") and not any(k in kinds for k in balance.soulless)


def _take_soul(skill: LoaderSkill, caster: Creature, corpse: Object) -> bool:
    """Preleva l'anima di `corpse` se c'e' posto; ritorna se l'ha presa (altrimenti avvisa)."""
    if not has_soul(corpse):
        _tell(skill, "no_soul", caster)
        return False
    if not gain_souls(caster):
        _tell(skill, "full", caster)
        return False
    corpse.state["soul_taken"] = True
    _tell(skill, "taken", caster)
    if corpse.state.get("level", 0) >= balance.objective_level and not (corpse.state.get("pc") and caster.name.lower() in corpse.keywords.lower().split()):
        objectives.add(caster, "souls_taken")  # PREDATORE DI ANIME
    return True


@object_handler("extract_soul")
def extract_soul(skill: LoaderSkill, caster: Creature, corpse: Object, level: int) -> None:
    """`preleva anima`: l'anima di un cadavere a terra entra tra quelle del necromante (+1)."""
    if not corpse.is_corpse:
        _tell(skill, "not_corpse", caster)
        return
    _take_soul(skill, caster, corpse)


@spell_handler("extract_soul_major")
def extract_soul_major(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`preleva anima maggiore`: l'anima dei cadaveri della stanza, fino a `params.max_corpses` (ognuno +1, finche' c'e' posto)."""
    corpses = [o for o in caster.room.objects_present if o.is_corpse][: skill.params["max_corpses"]]
    if not corpses:
        _tell(skill, "not_corpse", caster)
        return
    for corpse in corpses:
        if not _take_soul(skill, caster, corpse) and souls_of(caster) >= souls_max(caster):
            break


@spell_handler("absorb_souls")
def absorb_souls(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`assorbi anime` (e maggiore): spende `params.cost` anime e cura `params.dice`d`params.sides` + anime / 2 punti ferita (le anime
    contano prima di spenderle)."""
    cost, available = skill.params["cost"], souls_of(caster)
    if not spend_souls(caster, cost):
        _tell(skill, "few_souls", caster, cost=str(cost))
        return
    healed = roll(skill.params["dice"], skill.params["sides"]) + available // 2
    caster.hit_points_current = min(caster.hit_points_max, caster.hit_points_current + healed)
    _tell(skill, "healed", caster)
    caster.room.echo(f"skill:{skill.skill_id}.room", exclude=[caster], player=caster.name)


@spell_handler("black_feast")
def black_feast(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`banchetto nero`: il necromante e i compagni di gruppo svegli e non morti o infernali presenti recuperano fame, sete e
    movimento; 1 anima per ciascuno che partecipa (se mancano le anime partecipano solo i primi)."""
    guests = [caster, *(m for m in _group_mates(caster) if m.position > Position.SLEEPING and any(is_kind(m, k) for k in balance.soulless))]
    if souls_of(caster) < 1:
        _tell(skill, "few_souls", caster, cost="1")
        return
    for who in guests:
        if not spend_souls(caster, 1):
            break
        who.move_current = who.move_max
        for need in ("hunger", "thirst"):
            if hasattr(who, need):
                setattr(who, need, core_balance.character.max_condition)
        _tell(skill, "feast", who)


@object_handler("inviolate_rest")
def inviolate_rest(skill: LoaderSkill, caster: Creature, corpse: Object, level: int) -> None:
    """`riposo inviolato`: spende tutte le anime (minimo `params.min_souls`) e allunga la vita del cadavere di un giocatore di un'ora-mud ogni
    `params.souls_per_hour` anime."""
    if not corpse.is_corpse or not corpse.state.get("pc"):
        _tell(skill, "not_pc_corpse", caster)
        return
    if souls_of(caster) < skill.params["min_souls"]:
        _tell(skill, "few_souls", caster, cost=str(skill.params["min_souls"]))
        return
    given = souls_of(caster)
    spend_souls(caster, given)
    hours = given // skill.params["souls_per_hour"]
    corpse.state["decay"] = corpse.state.get("decay", 0) + hours
    _tell(skill, "done", caster, hours=str(hours))
