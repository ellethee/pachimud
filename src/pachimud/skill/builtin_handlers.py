"""Gli handler delle magie che i dati YAML non bastano a descrivere (vedi `skill/handlers.py`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.saving import is_immortal, saves_spell
from pachimud.common.helpers.dice import roll
from pachimud.fight.combat import damage, everyone, hit_or_miss
from pachimud.skill.effects import _area, _group_mates, _tell
from pachimud.skill.handlers import spell_handler
from pachimud.fight.combat import stop_all_fighting_with
from pachimud.weather import get_weather
from pachimud.weather.state import SKY_RAINING
from pachimud.zone.room.room import is_outside
from random import randint
from pachimud.skill.effects import _room, apply_affect
from pachimud.skill.effects import apply_affect
from pachimud.skill.effects import _room, revert_affect, run_object_effects
from pachimud.fight.combat import attackers, set_fighting
from pachimud.skill.effects import revert_affect
from pachimud.character.race.kinds import is_kind

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill

EXTRA_PLANAR = frozenset({"demon", "devil", "planar", "element", "astral", "god"})
"""Le razze extraplanari: le sole che `dispel evil` e `dispel good` possono scacciare."""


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
    mob.room = None  # type: ignore[assignment]


def _wmsg(skill: LoaderSkill, key: str, caster: Creature, victim: Creature) -> None:
    """Il testo `key` per chi lancia (`.you`), il bersaglio (`.victim`) e la stanza (`.room`)."""
    caster.qrm(to_me=f"skill:{skill.skill_id}.{key}.you", to_target=(victim, f"skill:{skill.skill_id}.{key}.victim"),
               to_room=f"skill:{skill.skill_id}.{key}.room")


@spell_handler("harm")
def harm(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Porta il bersaglio a 1d4 punti ferita (al massimo 100 di danno), se colpisce; uccide chi ne ha gia' meno."""
    dam = target.hit_points_current - roll(1, 4)
    if dam < 0:
        dam = 100  # "kill the suffering bastard"
    elif not hit_or_miss(caster, target):
        dam = 0
    if not caster.is_mob and not target.is_mob and not is_immortal(caster):
        caster.alignment -= 4
    damage(caster, target, min(dam, 100), skill)


@spell_handler("pword_kill")
def pword_kill(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Uccide chi ha al massimo `80 + livello * 1.5` punti ferita massimi (sempre, sopra il livello 53)."""
    if target.hit_points_max <= 80 + level + level // 2 or _top_level(caster) > 53:
        damage(caster, target, target.hit_points_max * 12, skill)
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
    """Chi non e' del gruppo cade e si fa male (`1d4 + livello + 1`); sotto il livello 5 viene inghiottito."""
    dam = roll(1, 4) + level + 1
    for mate in _group_mates(caster):
        _tell(skill, "avoid", mate)
    for victim in _area(caster):
        if victim.is_dead:
            continue
        if _top_level(victim) > 4:
            _tell(skill, "fall", victim)
            damage(caster, victim, dam, skill)
        else:
            caster.qrm(to_target=(victim, f"skill:{skill.skill_id}.hole.victim"), to_room=f"skill:{skill.skill_id}.hole.room")
            damage(caster, victim, victim.hit_points_max * 12, skill)
    for other in everyone(caster.srv):  # chi e' nella stessa zona, ma non qui, sente la terra tremare
        if other.room is not caster.room and not other.room.is_void and other.room.zone_id == caster.room.zone_id:
            _tell(skill, "zone", other)


def _dispel(skill: LoaderSkill, caster: Creature, victim: Creature, own_side_evil: bool) -> None:
    """`dispel evil` / `dispel good`: scacciano da questo piano le creature extra-planari. Un lanciatore
    dell'allineamento sbagliato (malvagio per `dispel evil`, buono per `dispel good`) colpisce sé stesso."""
    race = (victim.race_id or "").lower()
    if race not in EXTRA_PLANAR:
        _wmsg(skill, "laugh", caster, victim)
        return
    evil_side = caster.alignment <= -350 if own_side_evil else caster.alignment >= 350
    if evil_side:
        victim = caster
    elif (victim.alignment >= 350) if own_side_evil else (victim.alignment <= -350):
        _tell(skill, "protects", caster, target=victim.name)
        return
    if not saves_spell(victim, "spell"):
        _wmsg(skill, "banish", caster, victim)
        if not caster.is_mob and victim.is_mob:
            from pachimud.character.leveling import gain_exp  # in funzione: rompe un ciclo di import

            exp = victim.experience // 2
            gain_exp(caster, exp if own_side_evil else min(exp, 50000))  # type: ignore[arg-type]
        if victim.is_mob:
            _extract(victim)
    elif own_side_evil:
        _wmsg(skill, "resist", caster, victim)
        damage(caster, victim, 1, skill)


@spell_handler("dispel_evil")
def dispel_evil(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`dispel evil`."""
    _dispel(skill, caster, target, True)


@spell_handler("dispel_good")
def dispel_good(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`dispel good`."""
    _dispel(skill, caster, target, False)


@spell_handler("feeblemind")
def feeblemind(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`feeblemind`, la parte che dimentica: un giocatore perde del tutto una abilita' che conosce, a caso
    (i mob non hanno abilita')."""

    known = [k for k, v in getattr(target, "skill_percentages", {}).items() if v > 0]
    if known:
        target.skill_percentages[known[(randint(1, 100) - 1) % len(known)]] = 0  # type: ignore[attr-defined]


@spell_handler("slow_poison")
def slow_poison(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Se il bersaglio e' avvelenato, per 24 tick il veleno gli fa un quarto del danno."""

    if "POISON" in target.affects or getattr(target, "poison_ticks", 0) > 0:
        apply_affect(target, "SLOW_POISON", 24, {})
        _tell(skill, "target", target)
        _room(skill, "room", caster, target)


@spell_handler("fear")
def fear(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Se chi lancia ha al piu' 2 livelli meno del bersaglio e il tiro salvezza fallisce, il bersaglio fugge."""
    from pachimud.fight.combat import flee  # in funzione: rompe un ciclo di import

    if _top_level(caster) >= _top_level(target) - 2:
        if saves_spell(target, "spell"):
            _tell(skill, "resisted", target)
        else:
            flee(target)


@spell_handler("scare")
def scare(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`scare`: un bersaglio fino al livello 5 fugge."""
    from pachimud.fight.combat import flee  # in funzione: rompe un ciclo di import

    if _top_level(target) <= 5:
        flee(target)


@spell_handler("pword_blind")
def pword_blind(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Acceca chi ha al massimo 100 punti ferita (sempre, sopra il livello 53); la cecita' dura finche'
    non la cura `cure blind` (il bit c'e' senza un effetto temporaneo)."""
    if target.hit_points_max <= 100 or _top_level(caster) > 53:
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


DISPEL_ORDER: tuple[tuple[str, bool], ...] = (
    ("INVISIBLE", False), ("DETECT_INVIS", False), ("DETECT_EVIL", False), ("DETECT_MAGIC", False), ("SENSE_LIFE", False),
    ("SANCTUARY", False), ("PROTECT_EVIL", False), ("INFRARED", False), ("SLEEP", False), ("CHARM", False), ("WEAKNESS", False),
    ("STRENGTH", False), ("ARMOR", False), ("DETECT_POISON", False), ("BLESS", False), ("FLYING", False), ("WATER_BREATH", False),
    ("FIRESHIELD", False), ("FAERIE_FIRE", False), ("SILENCE", True), ("HASTE", True), ("SLOW", True), ("BARKSKIN", True),
    ("AID", False), ("SHIELD", False), ("TRUE_SIGHT", False), ("GLOBE_DARKNESS", False), ("GLOBE_MINOR_INV", False),
    ("GLOBE_MAJOR_INV", False), ("PROT_ENERGY_DRAIN", False), ("PROT_DRAGON_BREATH", False),
)
"""Gli effetti che `dispel magic` sa togliere, in ordine; `True`: li toglie senza tiro salvezza (stone skin,
curse, cecita', paralisi, veleno e le protezioni elementali no)."""
DISPELLABLE = frozenset(name for name, _ in DISPEL_ORDER)
_AGGRESSIVE = ("SANCTUARY", "FIRESHIELD")
"""Chi ha questi effetti, se e' un mob che non combatte, attacca chi li dissolve."""
_ROOM_TEXT = ("SANCTUARY", "FIRESHIELD", "FAERIE_FIRE")
"""Gli effetti che, dissolti, hanno anche un testo per la stanza."""


def _dispel_all(caster: Creature, victim: Creature, sure: bool) -> None:
    """Toglie da `victim` gli effetti di `DISPEL_ORDER`: tutti se `sure` (chi lancia e' almeno del suo
    livello), altrimenti solo quando il tiro salvezza fallisce, uno per uno; silence, haste, slow e barkskin sempre. Ognuno ha il
    suo testo (`skill:dispel_magic.effect.<NOME>`); un mob che non combatte e aveva sanctuary o fireshield attacca chi lo dissolve."""

    for name, always in DISPEL_ORDER:
        if name not in victim.affects:
            continue
        if always or sure or not saves_spell(victim, "spell"):
            revert_affect(victim, name)
            if name == "SANCTUARY" and victim is not caster and victim.is_mob and _top_level(victim) >= 51:  # SCACCIA MAGICO
                from pachimud import objectives

                objectives.add(caster, "sanctuary_dispels")
            victim.message(victim.t(f"skill:dispel_magic.effect.{name}"))
            if name in _ROOM_TEXT:
                victim.room.echo(f"skill:dispel_magic.room.{name}", exclude=[victim], target=victim.name)
        if name in _AGGRESSIVE and victim is not caster and victim.is_mob and attackers(victim) < 6 and victim.fighting is None:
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
    """`protection from evil` (24 tick) a chi lancia e al suo gruppo presente."""

    for who in (caster, *_group_mates(caster)):
        if "PROTECT_EVIL" not in who.affects:
            apply_affect(who, "PROTECT_EVIL", 24, {})
            _tell(skill, "target", who)


GROWTH_AFFECT = {"animal_growth": "ANIMAL_GROWTH", "insect_growth": "INSECT_GROWTH", "veggie_growth": "VEGGIE_GROWTH"}
"""L'effetto di ognuna delle tre magie `growth` (`GROWTH` e' il segno di uno qualsiasi)."""
_GROWTH_CHECKS = {
    "animal_growth": ("indoors", "kind", "already", "strong", "pc"),
    "insect_growth": ("kind", "indoors", "already", "strong", "pc"),
    "veggie_growth": ("kind", "already", "strong", "pc", "indoors"),
}
"""L'ordine dei controlli delle tre magie `growth` (ogni rifiuto ha il suo testo)."""


@spell_handler("growth")
def growth(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Il bersaglio (un mob del tipo giusto, piu' debole
    di meta' di chi lancia) raddoppia i punti ferita massimi e prende +5 a colpire e danno, +3 ai tiri salvezza per 12 tick
    (`2*livello` per le piante). I tre effetti sono distinti (`ANIMAL_GROWTH`...) e possono convivere; `veggie growth`
    raddoppia anche il livello del bersaglio, per sempre."""

    def refused(check: str) -> bool:
        return {
            "indoors": "INDOORS" in {f.upper() for f in getattr(caster.room, "flags", ())},
            "kind": not (target.race_id == "insect" if skill.skill_id == "insect_growth"
                         else is_kind(target, "animal" if skill.skill_id == "animal_growth" else "veggie")),
            "already": GROWTH_AFFECT[skill.skill_id] in target.affects,
            "strong": _top_level(target) * 2 > _top_level(caster),
            "pc": not target.is_mob,
        }[check]

    for check in _GROWTH_CHECKS[skill.skill_id]:
        if refused(check):
            _tell(skill, check, caster, target=target.name, target_gender=target.gender)
            return
    apply_affect(target, GROWTH_AFFECT[skill.skill_id], 2 * level if skill.skill_id == "veggie_growth" else 12,
                 {"hit_points_max": target.hit_points_max, "hitroll": 5, "damroll": 5, "saving_all": 3})
    if skill.skill_id == "veggie_growth":
        target.level = 2 * _top_level(target)  # `GET_LEVEL(victim, WARRIOR_LEVEL_IND) = 2*GetMaxLevel(victim)`
    target.room.echo(f"skill:{skill.skill_id}.room", exclude=[target], player=target.name, player_gender=target.gender)
    _tell(skill, "target", target)
