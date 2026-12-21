"""Gli handler delle magie che i dati YAML non bastano a descrivere (vedi `skill/handlers.py`)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.character.creature import has_skills, is_player
from pachimud.character.saving import is_immortal, saves_spell
from pachimud.common.helpers.dice import roll
from pachimud.fight.combat import damage, everyone, hit_or_miss
from pachimud.skill.effects import _area, _group_mates, _tell
from pachimud.skill.expr import evaluate
from pachimud.skill.handlers import spell_handler
from pachimud.skill.schema.loader_skill import Dispellable
from pachimud.fight.combat import stop_all_fighting_with
from pachimud.weather import get_weather
from pachimud.weather.state import SKY_RAINING
from pachimud.zone.room.room import is_outside
from random import randint
from pachimud.skill.effects import _room, apply_affect
from pachimud.skill.effects import revert_affect, run_object_effects
from pachimud.fight.combat import attackers, set_fighting
from pachimud.character.leveling import gain_exp
from pachimud.fight.combat import flee
from pachimud import objectives
from pachimud.config.balance import balance

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill

def _top_level(ch: Creature) -> int:
    """Il livello piu' alto tra le classi."""
    return max(ch.levels.values(), default=ch.level)


def _extract(mob: Creature) -> None:
    """Un mob esce dal gioco senza cadavere ne' esperienza."""

    stop_all_fighting_with(mob)
    mob.fighting = None
    mob.detach()
    if manager := getattr(mob.srv, "mob_manager", None):
        manager.mobs.pop(getattr(mob, "instance_id", None), None)
    if mob in mob.room.characters_present:
        mob.room.characters_present.remove(mob)
    mob.room = None


def _wmsg(skill: LoaderSkill, key: str, caster: Creature, victim: Creature) -> None:
    """Il testo `key` per chi lancia (`.you`), il bersaglio (`.victim`) e la stanza (`.room`)."""
    caster.qrm(to_me=f"skill:{skill.skill_id}.{key}.you", to_target=(victim, f"skill:{skill.skill_id}.{key}.victim"),
               to_room=f"skill:{skill.skill_id}.{key}.room")


@spell_handler("harm")
def harm(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Porta il bersaglio a 1d4 punti ferita (al massimo `max_damage` di danno), se colpisce; uccide chi ne ha gia' meno."""
    top = skill.param("max_damage")
    dam = target.hit_points_current - roll(1, 4)
    if dam < 0:
        dam = top  # "kill the suffering bastard"
    elif not hit_or_miss(caster, target):
        dam = 0
    if not caster.is_mob and not target.is_mob and not is_immortal(caster):
        caster.alignment -= 4
    damage(caster, target, min(dam, top), skill)


@spell_handler("pword_kill")
def pword_kill(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Uccide chi ha al massimo `hp_base + livello * 1.5` punti ferita massimi (sempre, sopra il grado `saint`)."""
    if target.hit_points_max <= skill.param("hp_base") + level + level // 2 or _top_level(caster) > balance.levels.saint:
        damage(caster, target, target.hit_points_max * skill.param("kill_factor"), skill)
    else:
        _tell(skill, "too_powerful", caster)


@spell_handler("call_lightning")
def call_lightning(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Serve il cielo piovoso all'aperto; `dice(livello + 2, 8)`, dimezzato dal tiro salvezza."""

    weather = get_weather()
    if not (is_outside(caster.room) and weather is not None and weather.sky >= SKY_RAINING):
        _tell(skill, "no_weather", caster)
        return
    dam = roll(level + 2, 8)
    damage(caster, target, dam >> 1 if saves_spell(target, "spell") else dam, skill)


@spell_handler("earthquake")
def earthquake(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Chi non e' del gruppo cade e si fa male (`1d4 + livello + 1`); fino al livello `hole_level` viene inghiottito."""
    dam = roll(1, 4) + level + 1
    for mate in _group_mates(caster):
        _tell(skill, "avoid", mate)
    for victim in _area(caster):
        if victim.is_dead:
            continue
        if _top_level(victim) > skill.param("hole_level"):
            _tell(skill, "fall", victim)
            damage(caster, victim, dam, skill)
        else:
            caster.qrm(to_target=(victim, f"skill:{skill.skill_id}.hole.victim"), to_room=f"skill:{skill.skill_id}.hole.room")
            damage(caster, victim, victim.hit_points_max * skill.param("kill_factor"), skill)
    for other in everyone(caster.srv):  # chi e' nella stessa zona, ma non qui, sente la terra tremare
        if other.room is not caster.room and not other.room.is_void and other.room.zone_id == caster.room.zone_id:
            _tell(skill, "zone", other)


@spell_handler("dispel")
def dispel(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Scaccia da questo piano le creature di `dispel:` (`dispel evil`, `dispel good`). Chi lancia stando dal lato
    che la magia scaccia colpisce sé stesso; un bersaglio del lato opposto è protetto."""
    spec = skill.dispel
    assert spec is not None  # lo garantisce lo schema
    victim = target
    if not spec.matches(victim):
        _wmsg(skill, "laugh", caster, victim)
        return
    side = -1 if spec.against == "evil" else 1
    if caster.alignment * side >= balance.alignment.good:
        victim = caster
    elif victim.alignment * side <= balance.alignment.evil:
        _tell(skill, "protects", caster, target=victim.name)
        return
    if not saves_spell(victim, "spell"):
        _wmsg(skill, "banish", caster, victim)
        if is_player(caster) and victim.is_mob:
            exp = victim.experience // 2
            gain_exp(caster, exp if spec.max_exp is None else min(exp, spec.max_exp))
        if victim.is_mob:
            _extract(victim)
    elif spec.resist_damage:
        _wmsg(skill, "resist", caster, victim)
        damage(caster, victim, spec.resist_damage, skill)


@spell_handler("feeblemind")
def feeblemind(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`feeblemind`, la parte che dimentica: un giocatore perde del tutto una abilita' che conosce, a caso
    (i mob non hanno abilita')."""

    known = [k for k, v in getattr(target, "skill_percentages", {}).items() if v > 0]
    if known and has_skills(target):
        target.skill_percentages[known[(randint(1, 100) - 1) % len(known)]] = 0


@spell_handler("slow_poison")
def slow_poison(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Se il bersaglio e' avvelenato, per `duration` tick il veleno gli fa un quarto del danno."""

    if "POISON" in target.affects or getattr(target, "poison_ticks", 0) > 0:
        apply_affect(target, "SLOW_POISON", skill.param("duration"), {})
        _tell(skill, "target", target)
        _room(skill, "room", caster, target)


@spell_handler("fear")
def fear(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Se chi lancia ha al piu' `level_margin` livelli meno del bersaglio e il tiro salvezza fallisce, il bersaglio fugge."""

    if _top_level(caster) >= _top_level(target) - skill.param("level_margin"):
        if saves_spell(target, "spell"):
            _tell(skill, "resisted", target)
        else:
            flee(target)


@spell_handler("scare")
def scare(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`scare`: un bersaglio fino al livello `max_level` fugge."""

    if _top_level(target) <= skill.param("max_level"):
        flee(target)


@spell_handler("pword_blind")
def pword_blind(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Acceca chi ha al massimo `max_hp` punti ferita (sempre, sopra il grado `saint`); la cecita' dura finche'
    non la cura `cure blind` (il bit c'e' senza un effetto temporaneo)."""
    if target.hit_points_max <= skill.param("max_hp") or _top_level(caster) > balance.levels.saint:
        target.affects["BLIND"] = 10**6
        _tell(skill, "target", target)
    else:
        _tell(skill, "too_powerful", caster)


@spell_handler("fly_group")
def fly_group(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Il volo (`level + 3` tick) a chi lancia e a tutto il suo gruppo presente."""

    for who in (caster, *_group_mates(caster)):
        apply_affect(who, "FLYING", level + 3, {})
        _tell(skill, "target", who)
        if who is not caster:
            _tell(skill, "caster", caster, target=who.name)


@spell_handler("remove_curse")
def remove_curse(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`remove curse` su una creatura: toglie la maledizione; se non ce l'ha, libera il primo oggetto `NODROP` che porta
    (gli oggetti bersaglio li gestisce l'effetto `object_unflags`). Tra giocatori vale +2 di allineamento."""

    if "CURSE" in target.affects:
        revert_affect(target, "CURSE")
        _tell(skill, "target", target)
        _room(skill, "room", caster, target)
    else:
        item = next((o for o in target.equipped.values() if o.no_drop), None)
        if item is not None:
            run_object_effects(skill, caster, item, level)
    if not caster.is_mob and not target.is_mob and not is_immortal(caster):
        caster.alignment += 2


def _dispellable(manager: Any) -> dict[str, tuple[LoaderSkill, Dispellable]]:
    """Gli effetti che `dispel magic` sa togliere: per nome, la prima magia `dispellable` che lo mette e le sue regole."""
    found: dict[str, tuple[LoaderSkill, Dispellable]] = {}
    for skill in manager.skills.values() if manager is not None else ():
        if skill.dispellable is False:
            continue
        rules = Dispellable() if skill.dispellable is True else skill.dispellable
        for name in skill.affect_names():
            found.setdefault(name, (skill, rules))
    return found


def _dispel_all(caster: Creature, victim: Creature, sure: bool) -> None:
    """Toglie da `victim` gli effetti delle magie `dispellable`: tutti se `sure` (chi lancia e' almeno del suo livello), altrimenti
    solo quando il tiro salvezza fallisce, uno per uno; quelli con `always` sempre."""
    for name, (skill, rules) in _dispellable(getattr(caster.srv, "skill_manager", None)).items():
        if name not in victim.affects:
            continue
        if rules.always or sure or not saves_spell(victim, "spell"):
            revert_affect(victim, name)
            if name == "SANCTUARY" and victim is not caster and victim.is_mob and _top_level(victim) >= balance.levels.low_immortal:  # SCACCIA MAGICO
                objectives.add(caster, "sanctuary_dispels")
            key = next((k for k in ("dispelled", "wear_off") if skill.message(k) is not None), None)
            if key is not None:
                victim.message(victim.t(f"skill:{skill.skill_id}.{key}"))
            if skill.message("dispelled.room") is not None:
                victim.room.echo(f"skill:{skill.skill_id}.dispelled.room", exclude=[victim], target=victim.name)
        if rules.angers and victim is not caster and victim.is_mob and attackers(victim) < 6 and victim.fighting is None:
            set_fighting(victim, caster)


@spell_handler("dispel_magic")
def dispel_magic(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`dispel magic` su una creatura: toglie gli effetti magici (solo gli oggetti non sono gestiti). Chi ha al massimo il
    livello di chi lancia perde tutto; gli altri hanno un tiro salvezza per ogni effetto."""
    _dispel_all(caster, target, _top_level(target) <= _top_level(caster))


@spell_handler("anti_magic_shell")
def anti_magic_shell(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Chi lo erge perde prima tutti i suoi effetti magici (`dispel magic` su di se')."""
    _dispel_all(caster, caster, True)


@spell_handler("protection_from_evil_group")
def protection_from_evil_group(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`protection from evil` (`duration` tick) a chi lancia e al suo gruppo presente."""

    for who in (caster, *_group_mates(caster)):
        if "PROTECT_EVIL" not in who.affects:
            apply_affect(who, "PROTECT_EVIL", skill.param("duration"), {})
            _tell(skill, "target", who)


@spell_handler("growth")
def growth(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Il bersaglio (un mob fra quelli di `growth:`, piu' debole di meta' di chi lancia) raddoppia i punti ferita massimi e
    prende +5 a colpire e danno, +3 ai tiri salvezza. Effetto in `affects:`; durata, controlli e raddoppio del livello in `growth:`."""
    spec = skill.growth
    assert spec is not None  # lo garantisce lo schema
    affect = skill.affects[0]

    def refused(check: str) -> bool:
        return {
            "indoors": "INDOORS" in {f.upper() for f in getattr(caster.room, "flags", ())},
            "kind": not spec.matches(target),
            "already": affect in target.affects,
            "strong": _top_level(target) * 2 > _top_level(caster),
            "pc": not target.is_mob,
        }[check]

    for check in spec.checks:
        if refused(check):
            _tell(skill, check, caster, target=target.name, target_gender=target.gender)
            return
    apply_affect(target, affect, evaluate(spec.duration, level=level),
                 {"hit_points_max": target.hit_points_max, "hitroll": 5, "damroll": 5, "saving_all": 3})
    if spec.doubles_level:
        target.level = 2 * _top_level(target)  # `GET_LEVEL(victim, WARRIOR_LEVEL_IND) = 2*GetMaxLevel(victim)`
    target.room.echo(f"skill:{skill.skill_id}.room", exclude=[target], player=target.name, player_gender=target.gender)
    _tell(skill, "target", target)
