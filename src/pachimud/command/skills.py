from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud import objectives
from pachimud.character.character import Character
from pachimud.character.classes.abilities import defined_classes
from pachimud.character.creature import Creature
from pachimud.character.leveling import guildmaster_in_room, lore_skills_in_room
from pachimud.character.saving import is_immortal
from pachimud.command.registry import command
from pachimud.skill.casting import cast

if TYPE_CHECKING:
    from pachimud.mob.mob import Mob
    from pachimud.skill.schema.loader_skill import LoaderSkill

GROUP = "skills"
GROUP_DESCRIPTION = "Abilita'"

LEARNED_BY_PRACTICE = 60
"""Oltre questa percentuale il maestro non insegna piu': si migliora solo usando l'abilita'."""
_HOW_GOOD = ((0, "not_learned"), (10, "awful"), (20, "bad"), (40, "poor"), (55, "average"), (70, "fair"), (80, "good"), (85, "very_good"))


def how_good(percent: int) -> str:
    """Il giudizio sulla percentuale (chiave `commands.skills.how_good.<giudizio>`)."""
    return next((name for limit, name in _HOW_GOOD if percent <= limit), "superb")


def _teachable(character: Character, master: Mob, skill: LoaderSkill) -> bool:
    """Il maestro insegna la voce a questo personaggio: una sua classe la ha a un livello gia' raggiunto e il maestro
    ha almeno 10 livelli piu' del minimo."""
    return any(
        cid in (master.teaches_class_ids or []) and character.levels.get(cid, 0) >= minimum and master.level - 10 >= minimum
        for cid, minimum in skill.levels.items()
    )


def _practice_list(character: Character, master: Mob | None, lore: set[str]) -> None:
    """L'elenco di cio' che si puo' praticare qui: le voci del maestro di lore e quelle che il maestro di gilda insegna."""
    lines = [character.t("commands.skills.practice.player.header", count=character.practices)]
    lang = getattr(character.player, "language", None)
    for skill in sorted(character.srv.skill_manager.skills.values(), key=lambda s: s.name):
        percent = character.skill_percentages.get(skill.skill_id, 0)
        if skill.skill_id in lore:
            lines.append(f"[lore] {skill.title(lang)} " + character.t(f"commands.skills.how_good.{how_good(percent)}"))
        elif master and _teachable(character, master, skill):
            minimum = min(v for c, v in skill.levels.items() if c in character.levels)
            lines.append(f"[{minimum}] {skill.title(lang)} " + character.t(f"commands.skills.how_good.{how_good(percent)}"))
    character.tell(*lines)


def _practice_refusal(character: Character, skill: LoaderSkill | None, master: Mob | None, lore: set[str]) -> str | None:
    """Perche' non si puo' praticare `skill` qui (chiave `commands.skills.practice.errors.<x>`), o `None` se si puo'."""
    taught_as_lore = skill is not None and skill.skill_id in lore  # il maestro di lore non guarda classe ne' livello
    if skill is None or not (taught_as_lore or any(c in character.levels for c in skill.levels)):
        return "unknown"
    if not taught_as_lore and not any(character.levels.get(c, 0) >= v for c, v in skill.levels.items()):
        return "too_weak"
    if not taught_as_lore and (master is None or not _teachable(character, master, skill)):
        return "master_too_weak"
    if character.practices <= 0:
        return "no_practices"
    if skill.skill_id in character.known_skill_ids and character.skill_percentages.get(skill.skill_id, 0) >= LEARNED_BY_PRACTICE:
        return "nothing_more"
    return None


def _train(character: Character, skill: LoaderSkill) -> None:
    """Spende una pratica: la voce si impara (o migliora) e, al massimo, si annuncia e conta per l'obiettivo."""
    character.message(character.t("commands.skills.practice.player.train"))
    character.practices -= 1
    if skill.skill_id not in character.known_skill_ids:
        character.known_skill_ids.append(skill.skill_id)
    percent = character.skill_percentages.get(skill.skill_id, 0)
    if percent < LEARNED_BY_PRACTICE:
        tables = character.srv.ability_tables
        percent = min(skill.max_learn, percent + tables.learn_bonus(character.intelligence))
        character.skill_percentages[skill.skill_id] = percent
    if percent >= skill.max_learn:
        character.message(character.t("commands.skills.practice.player.expert"))
        objectives.once(character, "mastered_skills", f"{character.name}:{skill.skill_id}")  # MAESTRO DI GILDA


@command("practice")
def practice_cmd(character: Character, *words: str) -> None:
    """Dal maestro di gilda: elenca cio' che puoi praticare o ne pratica una voce (come le gilde)."""
    if not character.player or is_immortal(character):
        return
    masters, lore = guildmaster_in_room(character), lore_skills_in_room(character)
    if not masters and not lore:
        character.message(character.t("commands.skills.practice.errors.no_guildmaster"))
        return
    master = masters[0] if masters else None
    if not words:
        _practice_list(character, master, lore)
        return
    skill = character.srv.skill_manager.find(" ".join(words))
    if (refusal := _practice_refusal(character, skill, master, lore)) is not None:
        character.message(character.t(f"commands.skills.practice.errors.{refusal}"))
    else:
        assert skill is not None
        _train(character, skill)


@command("skills")
def skills_cmd(character: Character, *_: str) -> None:
    """Elenca le abilita' e gli incantesimi che conosci, con la percentuale."""
    if not character.player:
        return
    manager = character.srv.skill_manager
    known = [manager.skills[s] for s in character.known_skill_ids if s in manager.skills]
    known += [manager.skills[s] for s in character.skill_percentages if s in manager.skills and s not in character.known_skill_ids]
    if not known:
        character.message(character.t("commands.skills.skills.errors.none"))
        return
    lines = []
    lang = getattr(character.player, "language", None)
    for skill in sorted(known, key=lambda s: s.name):
        percent = character.skill_percentages.get(skill.skill_id, 0)
        lines.append(f"{skill.title(lang)}: {percent}% " + character.t(f"commands.skills.how_good.{how_good(percent)}"))
    character.tell(*lines)


@command("cast")
def cast_cmd(character: Creature, *words: str) -> None:
    """Lancia una magia (`cast 'magic missile' orco`): serve la classe, il mana e la concentrazione."""

    cast(character, words)


NOT_AVAILABLE = 51
"""`LOW_IMMORTAL`: il livello scritto per una classe che la magia non ha."""


@command("allspells")
def spells_cmd(character: Creature, *_: str) -> None:
    """Elenca tutte le magie con il mana e il livello a cui le imparano le classi."""
    if character.is_mob:
        return
    manager = character.srv.skill_manager
    columns = sorted(((cls.spell_column, cid, cls.abbreviation) for cid, cls in defined_classes(character).items() if cls.spell_column is not None))
    lines = ["[#  ] %-30s  MANA, %s" % ("SPELL/SKILL", ", ".join(name for _, _, name in columns))]
    spells = sorted((s for s in manager.skills.values() if s.kind == "spell"), key=lambda s: s.name)
    for number, spell in enumerate(spells, 1):
        levels = " ".join("%3d" % spell.levels.get(cid, NOT_AVAILABLE) for _, cid, _ in columns)
        lines.append("[%3d] %-30s  <%3d> %s" % (number, spell.title(getattr(character.player, "language", None)), spell.mana, levels))
    character.message("\n".join(lines))


@command("mind")
def mind_cmd(character: Creature, *words: str) -> None:
    """Usa un potere psionico (`mind 'psychic crush' orco`): solo per gli psionici puri, senza parole e senza anti-magia."""

    cast(character, words, mode="mind")
