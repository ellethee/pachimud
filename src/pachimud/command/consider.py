"""`consider`: quanto e' forte un mob rispetto a te, piu' i dettagli delle abilita' `consider <tipo>`."""

from random import randint

from pachimud.character.creature import Creature
from pachimud.character.equipment import equip_bonus
from pachimud.character.race.kinds import KINDS, is_kind
from pachimud.character.saving import is_immortal, max_level
from pachimud.fight.combat import armor_class, attacks_per_round, has_flag, set_wait, violence_pulses

from .args import MaybeCritter
from .registry import command
from pachimud.fight.combat import thac0

GROUP = "explore"
GROUP_DESCRIPTION = "Esplorazione"

_LEVEL_STEPS = ((-10, "trivial"), (-5, "easy5"), (-3, "easy3"), (-2, "easy2"), (-1, "easy1"), (0, "even"), (1, "luck1"), (2, "luck2"),
                (3, "luck3"), (5, "cocky"), (10, "fool"), (30, "mad"))
"""`diff` (livello e classi del mob meno i tuoi) fino a cui vale la frase; oltre l'ultimo, `suicide`."""
_RATIO_STEPS = ((1.0, "max"), (0.75, "one_half"), (0.6, "third"), (0.4, "same"), (0.3, "bit_lower"), (0.1, "lower"))
_DAMAGE_STEPS = ((2.0, "low"), (4.0, "noticeable"), (10.0, "high"), (15.0, "very_high"), (25.0, "painful"), (35.0, "extremely_painful"))
_ATTACK_STEPS = ((1.0, "few"), (2.0, "two"), (3.0, "some"), (5.0, "quite_a_few"), (9.0, "many"))


def get_approx(num: int, perc: int) -> int:
    """`num` con un errore tanto minore quanto piu' alta e' la percentuale `perc` (0-100)."""
    adj = max(0, 100 - perc) * 2
    perc += randint(1, adj) if adj else 0
    return int(num * (perc * 2 / 200.0))


def mob_level_bonus(mob: Creature) -> int:
    """I mob maghi (+5) e guerrieri (+3), gli attacchi in piu' e i punti ferita alti pesano nel confronto."""
    bonus = (5 if has_flag(mob, "MAGIC_USER") else 0) + (3 if has_flag(mob, "WARRIOR") else 0)
    bonus += int((float(getattr(mob, "attacks", 1)) - 1) * 3)
    level = max_level(mob)
    return bonus + sum(extra for factor, extra in ((8, 1), (12, 2), (16, 3), (20, 4)) if mob.hit_points_current > level * factor)


def _hitroll(ch: Creature) -> int:
    """Il bonus per colpire dagli effetti attivi e dagli oggetti indossati."""
    return sum(m.get("hitroll", 0) for m in ch.affect_mods.values()) + equip_bonus(ch, "HITROLL", "HITNDAM")


def _damroll(ch: Creature) -> int:
    """Il bonus al danno dagli effetti attivi e dagli oggetti indossati."""
    return sum(m.get("damroll", 0) for m in ch.affect_mods.values()) + equip_bonus(ch, "DAMROLL", "HITNDAM")


def _ratio(ch: Creature, key: str, value: float) -> str:
    """Il rapporto tra il valore del mob e il tuo, come frase."""
    name = next((n for limit, n in _RATIO_STEPS if value > limit), "lowest")
    return ch.t(f"commands.explore.consider.{key}.{name}")


def _detail(ch: Creature, victim: Creature, learn: int) -> list[str]:
    """Le righe con le stime sul mob (punti ferita, CA, attacchi, danno, tiro per colpire) che dipendono dall'abilita' `consider`."""
    t, lines = ch.t, []
    num, mine = get_approx(victim.hit_points_max, learn), ch.hit_points_max or 1
    lines.append(t("commands.explore.consider.hp", ratio=_ratio(ch, "ratio_m", int(num / mine))))
    num, mine = get_approx(armor_class(victim), learn), armor_class(ch) or 1
    lines.append(t("commands.explore.consider.ac", ratio=_ratio(ch, "ratio_f", int(num / mine))))
    if learn > 60:
        attacks = get_approx(int(attacks_per_round(victim)), learn)
        name = next((n for limit, n in _ATTACK_STEPS if attacks < limit), "enormous")
        lines.append(t("commands.explore.consider.attacks", count=t(f"commands.explore.consider.attack_count.{name}")))
    if learn > 70:
        dice, size = get_approx(getattr(victim, "damage_dice_count", 0), learn), get_approx(getattr(victim, "damage_die_size", 0), learn) or 1
        dam = dice * (size / 2.0)
        name = "minimal" if dam < 1.0 else next((n for limit, n in _DAMAGE_STEPS if dam <= limit), "deadly")
        lines.append(t("commands.explore.consider.damage", level=t(f"commands.explore.consider.damage_level.{name}")))
    if learn > 80:

        num, mine = get_approx(_hitroll(victim), learn), 21 - thac0(ch) or 1
        lines.append(t("commands.explore.consider.thac0", ratio=_ratio(ch, "ratio_f", int(num / mine) if mine > 0 else 2.0)))
        num, mine = get_approx(_damroll(victim), learn), _damroll(ch) or 1
        lines.append(t("commands.explore.consider.damroll", ratio=_ratio(ch, "ratio_m", int(num / mine))))
    return lines


@command("consider")
def consider_cmd(character: Creature, target: MaybeCritter = None, *_: str) -> None:
    """Valuta un mob: quanto sarebbe difficile combatterlo, e con le abilita' `consider <tipo>` anche le sue statistiche."""
    ch = character
    if target is None:
        ch.message(ch.t("commands.explore.consider.errors.who"))
        return
    if target is ch:
        ch.message(ch.t("commands.explore.consider.errors.self"))
        return
    if not target.is_mob:
        ch.message(ch.t("commands.explore.consider.errors.player"))
        target.message(target.t("commands.explore.consider.target_player", player=ch.name))
        return
    ch.room.echo("commands.explore.consider.room", exclude=[ch, target], player=ch.name, target=target.name)
    target.message(target.t("commands.explore.consider.target", player=ch.name))
    if is_immortal(ch):
        ch.message(ch.t("commands.explore.consider.errors.immortal", target=target.name))
        return
    diff = (max_level(target) + max(1, len(target.levels)) - max_level(ch) - max(1, len(ch.levels))) + mob_level_bonus(target)
    lines = [ch.t(f"commands.explore.consider.level.{next((n for limit, n in _LEVEL_STEPS if diff <= limit), 'suicide')}")]
    percent = getattr(ch, "skill_percentages", {})
    learn = 0
    for kind in KINDS:
        learned = percent.get(f"consider_{kind}", 0)
        if learned and is_kind(target, kind):
            learn = max(learn, learned // 2 if kind == "other" else learned)
            lines.append(ch.t(f"commands.explore.consider.kind.{kind}", target=target.name))
    learn = min(learn, 95)
    if learn:
        set_wait(ch, violence_pulses(ch) * 2)
        lines += _detail(ch, target, learn)
    ch.tell(*lines)
