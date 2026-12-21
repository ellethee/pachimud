"""`consider`: quanto e' forte un mob rispetto a te, piu' i dettagli delle abilita' `consider <tipo>`."""

from operator import gt, le, lt
from random import randint

from pachimud.character.creature import Creature
from pachimud.character.equipment import equip_bonus
from pachimud.character.race.kinds import KINDS, is_kind
from pachimud.character.saving import is_immortal, max_level
from pachimud.fight.combat import armor_class, attacks_per_round, has_flag, set_wait, violence_pulses

from .args import MaybeCritter
from .registry import command
from pachimud.fight.combat import thac0
from pachimud.config.balance import balance
from pachimud.config.presentation import presentation

GROUP = "explore"
GROUP_DESCRIPTION = "Esplorazione"


def get_approx(num: int, perc: int) -> int:
    """`num` con un errore tanto minore quanto piu' alta e' la percentuale `perc` (0-100)."""
    adj = max(0, 100 - perc) * 2
    perc += randint(1, adj) if adj else 0
    return int(num * (perc * 2 / 200.0))


def mob_level_bonus(mob: Creature) -> int:
    """I mob maghi (+5) e guerrieri (+3), gli attacchi in piu' e i punti ferita alti pesano nel confronto."""
    bonus = (balance.mobs.bonus_magic_user if has_flag(mob, "MAGIC_USER") else 0) + (balance.mobs.bonus_warrior if has_flag(mob, "WARRIOR") else 0)
    bonus += int((float(getattr(mob, "attacks", 1)) - 1) * balance.mobs.bonus_per_attack)
    level = max_level(mob)
    return bonus + sum(extra for factor, extra in balance.mobs.bonus_hit_points if mob.hit_points_current > level * factor)


def _hitroll(ch: Creature) -> int:
    """Il bonus per colpire dagli effetti attivi e dagli oggetti indossati."""
    return sum(m.get("hitroll", 0) for m in ch.affect_mods.values()) + equip_bonus(ch, "HITROLL", "HITNDAM")


def _damroll(ch: Creature) -> int:
    """Il bonus al danno dagli effetti attivi e dagli oggetti indossati."""
    return sum(m.get("damroll", 0) for m in ch.affect_mods.values()) + equip_bonus(ch, "DAMROLL", "HITNDAM")


def _ratio(ch: Creature, key: str, value: float) -> str:
    """Il rapporto tra il valore del mob e il tuo, come frase."""
    name = presentation.consider.ratio.pick(value, gt)
    return ch.t(f"commands.explore.consider.{key}.{name}")


def _detail(ch: Creature, victim: Creature, learn: int) -> list[str]:
    """Le righe con le stime sul mob (punti ferita, CA, attacchi, danno, tiro per colpire) che dipendono dall'abilita' `consider`."""
    t, lines = ch.t, []
    num, mine = get_approx(victim.hit_points_max, learn), ch.hit_points_max or 1
    lines.append(t("commands.explore.consider.hp", ratio=_ratio(ch, "ratio_m", int(num / mine))))
    num, mine = get_approx(armor_class(victim), learn), armor_class(ch) or 1
    lines.append(t("commands.explore.consider.ac", ratio=_ratio(ch, "ratio_f", int(num / mine))))
    if learn > presentation.consider.detail_attacks:
        attacks = get_approx(int(attacks_per_round(victim)), learn)
        name = presentation.consider.attacks.pick(attacks, lt)
        lines.append(t("commands.explore.consider.attacks", count=t(f"commands.explore.consider.attack_count.{name}")))
    if learn > presentation.consider.detail_damage:
        dice, size = get_approx(getattr(victim, "damage_dice_count", 0), learn), get_approx(getattr(victim, "damage_die_size", 0), learn) or 1
        dam = dice * (size / 2.0)
        name = presentation.consider.damage.pick(dam, le)
        lines.append(t("commands.explore.consider.damage", level=t(f"commands.explore.consider.damage_level.{name}")))
    if learn > presentation.consider.detail_hit:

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
    lines = [ch.t(f"commands.explore.consider.level.{presentation.consider.level.pick(diff, le)}")]
    percent = getattr(ch, "skill_percentages", {})
    learn = 0
    for kind in KINDS:
        learned = percent.get(f"consider_{kind}", 0)
        if learned and is_kind(target, kind):
            learn = max(learn, learned // 2 if kind == "other" else learned)
            lines.append(ch.t(f"commands.explore.consider.kind.{kind}", target=target.name))
    learn = min(learn, presentation.consider.max_percent)
    if learn:
        set_wait(ch, violence_pulses(ch) * 2)
        lines += _detail(ch, target, learn)
    ch.tell(*lines)
