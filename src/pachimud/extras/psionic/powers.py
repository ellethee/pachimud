"""I poteri psionici che i dati YAML non descrivono: si usano con
`mind '<potere>' [bersaglio]` (`cast` con `mode="mind"`).

shortcut: `disintegrate` tira
il tiro salvezza degli oggetti e' quello del fuoco (la tabella non ha una colonna per la disintegrazione), e distrugge anche il contenuto di un
contenitore indossato; `ultra blast` dimezza il danno di chi segue (il `dam >>= 1` resta per le vittime dopo)."""

from __future__ import annotations

from random import randint
from typing import TYPE_CHECKING

from pachimud.character.enums import Position
from pachimud.character.equipment import unequip
from pachimud.character.classes.abilities import classes_of
from pachimud.character.saving import is_immortal, max_level, saves_spell
from pachimud.common.helpers.dice import roll
from pachimud.fight.combat import damage, set_fighting, set_wait, violence_pulses
from pachimud.object.damage import FIRE, item_save
from pachimud.skill.effects import _area, _group_mates, _room, _tell, apply_affect
from pachimud.skill.handlers import CAST_REST, spell_handler
from pachimud.fight.combat import has_flag
from pachimud.extras.psionic.balance import balance
from pachimud.fight.ranged import direction_of
from pachimud.command.movement import move
from pachimud.config.balance import balance as core_balance

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill



def _flag(victim: Creature, flag: str) -> bool:
    """Il mob ha il flag: un giocatore mai."""

    return victim.is_mob and has_flag(victim, flag)


def _tower(victim: Creature) -> bool:
    return victim.is_affected("TOWER_IRON_WILL")


@spell_handler("disintegrate")
def disintegrate(skill: LoaderSkill, caster: Creature, victim: Creature, level: int) -> None:
    """`level`d10; se non si salva distrugge gli oggetti indossati che non resistono, altrimenti il danno dimezza."""
    dam = roll(level, 10)
    if not saves_spell(victim, "spell"):
        for pos, item in list(victim.equipped.items()):
            if not item_save(item, FIRE):
                caster.message(caster.t(f"skill:{skill.skill_id}.item.you", object=item.short_description, target=victim.name))
                victim.room.echo(f"skill:{skill.skill_id}.item.room", exclude=[caster], object=item.short_description,
                                 target=victim.name)  # anche la vittima vede sparire il suo oggetto
                unequip(victim, pos)
            else:
                victim.message(victim.t(f"skill:{skill.skill_id}.safe.victim", object=item.short_description))
                victim.room.echo(f"skill:{skill.skill_id}.safe.room", exclude=[caster, victim], object=item.short_description,
                                 target=victim.name)
    else:
        dam >>= 1
    if not caster.is_mob and not victim.is_mob and not is_immortal(caster):
        caster.alignment -= 2
    damage(caster, victim, dam, skill)


@spell_handler("telekinesis")
def telekinesis(skill: LoaderSkill, caster: Creature, victim: Creature, level: int) -> None:
    """Senza combattere sposta il bersaglio di una stanza (`telekinesis <chi> <direzione>`); in combattimento, se
    non si salva, lo sbatte a terra."""

    def say(key: str) -> None:
        caster.qrm(to_me=f"skill:{skill.skill_id}.{key}.you", to_target=(victim, f"skill:{skill.skill_id}.{key}.victim"),
                   to_room=f"skill:{skill.skill_id}.{key}.room", params={"player": caster.name, "target": victim.name})

    rest = CAST_REST.get()
    if caster.fighting is None:
        found = direction_of(caster, rest[1]) if len(rest) > 1 else None  # anche abbreviata e nella lingua di chi lancia
        if found is None:
            _tell(skill, "direction", caster)
            return
        direction = found.name.lower()
        if saves_spell(victim, "spell") or (_flag(victim, "SENTINEL") and _flag(victim, "HUGE")):  # un enorme che sta fermo non si sposta
            say("resist")
            set_fighting(victim, caster)
        else:
            say("shove")
            move(victim, direction)
    elif saves_spell(victim, "spell") or _flag(victim, "HUGE"):
        say("fail")
    else:
        say("smash")
        victim.position = Position.SITTING
        if victim.fighting is None:
            set_fighting(victim, caster)
        set_wait(victim, violence_pulses(victim))


@spell_handler("cell_adjustment")
def cell_adjustment(skill: LoaderSkill, caster: Creature, victim: Creature, level: int) -> None:
    """Solo su se' stessi, cura `heal` punti ferita e lascia esausti (storditi) un mortale."""
    if caster is not victim:
        _tell(skill, "others", caster)
        return
    _tell(skill, "start", caster)
    caster.room.echo(f"skill:{skill.skill_id}.trance", exclude=[caster], player=caster.name)
    heal = skill.params["heal"]
    if caster.hit_points_current + heal > caster.hit_points_max:
        caster.hit_points_current = caster.hit_points_max
        _tell(skill, "full", caster)
    else:
        caster.hit_points_current += heal
        _tell(skill, "some", caster)
    if max_level(caster) < core_balance.levels.low_immortal:
        _tell(skill, "exhausted", caster)
        caster.room.echo(f"skill:{skill.skill_id}.exhausted.room", exclude=[caster], player=caster.name)
        set_wait(caster, violence_pulses(caster) * skill.params["exhausted_wait"])
        caster.position = Position.STUNNED


@spell_handler("chameleon")
def chameleon(skill: LoaderSkill, caster: Creature, victim: Creature, level: int) -> None:
    """`mind_chameleon`: ci si nasconde."""
    caster.hidden = True
    _tell(skill, "you", caster)
    caster.room.echo(f"skill:{skill.skill_id}.room", exclude=[caster], player=caster.name)


@spell_handler("psi_strength")
def psi_strength(skill: LoaderSkill, caster: Creature, victim: Creature, level: int) -> None:
    """+Forza per `2*level` tick: un mob 1d6, altrimenti il dado piu' grande fra quelli delle classi di
    chi lancia (`tables/psionic.yaml`: guerriero o barbaro 1d8, chierico, ladro o psionico 1d6, altri 1d4)."""
    if victim.is_affected("PSI_STRENGTH"):
        _tell(skill, "nothing", caster)
        return
    if victim.is_mob:
        bonus = randint(1, 6)
    else:
        bonus = randint(1, balance.die_for(list(classes_of(caster))))
    apply_affect(victim, "PSI_STRENGTH", 2 * level, {"strength": bonus})
    _tell(skill, "target", victim)
    _room(skill, "room", caster, victim)


@spell_handler("psychic_crush")
def psychic_crush(skill: LoaderSkill, caster: Creature, victim: Creature, level: int) -> None:
    """`level`d6 + livello/2; salvandosi dimezza (e con la torre di volonta' di ferro non fa nulla), senza
    salvarsi la torre lo dimezza."""
    dam = roll(level, 6) + level // 2
    if saves_spell(victim, "spell"):
        dam >>= 1
        if _tower(victim):
            dam = 0
    if _tower(victim):
        dam >>= 1
    damage(caster, victim, dam, skill)


@spell_handler("ultra_blast")
def ultra_blast(skill: LoaderSkill, caster: Creature, victim: Creature, level: int) -> None:
    """Onda di energia su tutti nella stanza fuori dal gruppo: `level`d4 + livello; chi si salva ne prende meta'
    (nulla con la torre di volonta' di ferro), la torre dimezza chi non si salva."""
    dam = roll(level, 4) + level
    for mate in _group_mates(caster):
        _tell(skill, "avoid", mate)
    for target in _area(caster):
        if target.is_dead:
            continue
        if not saves_spell(target, "spell"):
            if _tower(target):
                dam >>= 1
        else:
            dam >>= 1
            if _tower(target):
                dam = 0
        damage(caster, target, dam, skill)
