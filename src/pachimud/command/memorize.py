from typing import TYPE_CHECKING
"""`memorize` e `recall` degli stregoni."""

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.character.riding import is_humanoid
from pachimud.character.saving import is_immortal
from pachimud.command.registry import command
from pachimud.character.classes.abilities import best_magic_class, classes_of, defined_classes, levels_with
from pachimud.skill.casting import find_spell
from pachimud.skill.memorize import (
    contemporary_ok, duration, learning, max_per_spell, memorized, sorcerer_level, stop_learning, total_max, total_memorized,
)
from pachimud.command.skills import how_good
from pachimud.skill.casting import cast

if TYPE_CHECKING:
    from pachimud.skill.manager import SkillManager

GROUP = "skills"


def _refusal(ch: Character) -> str | None:
    """La chiave di `commands.memorize.errors` con cui `memorize` rimanda chi non e' stregone al suo mestiere, o `None` se la
    classe ha la capacita' `memorize` (o il personaggio non ha classi con un `cast_order`)."""
    best = best_magic_class(ch)
    cls = ch.class_defs.get(best) if best else None
    return None if cls is None or "memorize" in cls.abilities else cls.memorize_refusal or "not_your_way"


def _spellbook(ch: Character, manager: "SkillManager", lines: list[str]) -> None:
    """Il libro: gli incantesimi dello stregone che conosci, con la percentuale e quante volte sono memorizzati."""

    for skill in sorted(manager.skills.values(), key=lambda s: s.name):
        level = min(levels_with(skill.levels, classes_of(ch), "spellbook").values(), default=0)
        if skill.kind != "spell" or not level or level > sorcerer_level(ch) or skill.skill_id not in ch.known_skill_ids:
            continue
        percent = ch.skill_percentages.get(skill.skill_id, 0)
        row = f"[{level:3d}] {skill.title(getattr(ch.player, "language", None)):>27} " + ch.t(f"commands.skills.how_good.{how_good(percent)}")
        if (n := memorized(ch).get(skill.skill_id, 0)):
            row += f" x{n}"
        lines.append(row)


@command("memorize")
def memorize_cmd(character: Creature, *words: str) -> None:
    """`memorize` mostra il libro; `memorize '<incantesimo>'` lo studia: dopo qualche tick lo puoi lanciare con `recall`."""
    ch = character
    if not isinstance(ch, Character) or not ch.player:
        return
    if not is_humanoid(ch):  # serve essere umanoidi, prima di ogni altro controllo
        ch.message(ch.t("commands.memorize.errors.not_humanoid"))
        return
    if (key := _refusal(ch)) and not is_immortal(ch):
        ch.message(ch.t(f"commands.memorize.errors.{key}"))
        return
    manager = ch.srv.skill_manager  # type: ignore[union-attr, attr-defined]
    text = " ".join(words)
    if not contemporary_ok(ch) and text:
        ch.message(ch.t("commands.memorize.errors.too_many"))
        return
    if not text:
        lines = [ch.t("commands.memorize.header", per_spell=max_per_spell(ch), total=total_max(ch), now=total_memorized(ch)),
                 ch.t("commands.memorize.book")]
        _spellbook(ch, manager, lines)
        ch.tell(*lines)
        return
    if ch.position > Position.SITTING:
        ch.message(ch.t("commands.memorize.errors.sit"))
        stop_learning(ch)
        return
    skill, _ = find_spell(manager, tuple(text.strip("'").split()))  # il parser toglie gia' gli apici, come per `cast`
    if skill is None:
        ch.message(ch.t("commands.memorize.errors.not_found"))
    elif not (book := levels_with(skill.levels, defined_classes(ch), "spellbook")):
        ch.message(ch.t("commands.memorize.errors.not_memorizable"))
    elif not is_immortal(ch) and skill.skill_id not in ch.known_skill_ids:
        ch.message(ch.t("commands.memorize.errors.not_learned"))
    elif not is_immortal(ch) and min(book.values()) > sorcerer_level(ch):
        ch.message(ch.t("commands.memorize.errors.too_weak"))
    else:
        if not learning(ch):
            ch.room.echo("commands.memorize.room", exclude=[ch], player=ch.name)
        learning(ch).append([skill.skill_id, duration(ch, skill)])
        ch.message(ch.t("commands.memorize.start"))


@command("recall")
def recall_cmd(character: Creature, *words: str) -> None:
    """`recall '<incantesimo>' [bersaglio]`: lancia un incantesimo memorizzato, senza mana; una copia si perde."""

    cast(character, words, mode="recall")
