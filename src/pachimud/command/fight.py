import random
from random import randint
from logging import getLogger

from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.fight.combat import (
    attackers, check_peaceful, flee, hit, learn_from_mistake, set_fighting, set_wait, stop_fighting, violence_pulses,
)

from .registry import command
from pachimud.common.helpers.numbers import is_uint
from pachimud.common.helpers.target import get_character_target
from pachimud.hooks import pvp_error
from pachimud.skill.memorize import interrupt_study

log = getLogger(__name__)

GROUP = "fight"
GROUP_DESCRIPTION = "Combattimento"


def _switch_opponents(ch: Creature, target: Creature) -> None:
    """Abilita' `switch opponents`: in combattimento si cambia avversario con la percentuale imparata."""
    learned = getattr(ch, "skill_percentages", {}).get("switch_opponents", 0)
    if target is ch.fighting or not learned:
        ch.message(ch.t("commands.fight.attack.errors.busy"))
    elif randint(1, 101) < learned:
        stop_fighting(ch)
        if attackers(target) < 5:
            set_fighting(ch, target)
        else:
            ch.message(ch.t("skill:switch_opponents.no_room"))
        ch.qrm(to_me="skill:switch_opponents.done", to_room="skill:switch_opponents.room")
        set_wait(ch, violence_pulses(ch) + 2)
    else:
        ch.message(ch.t("skill:switch_opponents.confused"))
        stop_fighting(ch)
        learn_from_mistake(ch, "switch_opponents", 95)
        set_wait(ch, violence_pulses(ch) * 2)


@command("attack")
def attack(character: Creature, *words: str) -> None:
    """Attacca un personaggio o una creatura: serve essere in piedi; si colpisce subito."""

    if check_peaceful(character):  # si guarda la stanza prima del bersaglio
        return
    if not words:
        character.message(character.t("commands.fight.attack.help.usage"))
        return
    if (target := get_character_target(character, words[0].lower())) is None:
        character.message(character.t("common.no_critter_found", name=words[0].lower()))
    elif target is character:
        character.message(character.t("commands.fight.attack.errors.self"))
    elif target is character.following and character.is_affected("CHARM"):
        character.message(character.t("commands.fight.attack.errors.master", target=target.name))
    elif not character.is_mob and getattr(target, "mount_owner", None):  # nessun giocatore uccide una cavalcatura personale
        character.message(character.t("commands.fight.attack.errors.personal_mount"))
    elif (reason := pvp_error(character, target)) is not None:  # il PKILL e' vietato fuori da arena e sfide
        character.message(character.t(reason))
    elif character.fighting is not None:
        _switch_opponents(character, target)
    elif character.position < Position.STANDING:
        character.message(character.t("commands.fight.attack.errors.position"))
    else:
        hit(character, target)


@command("flee")
def flee_cmd(character: Creature, *_: str) -> None:
    """Fugge dal combattimento in una direzione a caso."""
    if not character.is_affected("BERSERK"):  # fuggire interrompe studio e meditazione, dopo il rifiuto del berserk
        interrupt_study(character)
    flee(character)


@command("wimpy")
def wimpy_cmd(character: Creature, *args: str) -> None:
    """Imposta sotto quanti punti ferita si fugge da soli (0 = mai)."""
    if not hasattr(character, "wimpy_level"):
        return
    if not args:
        character.message(character.t("commands.fight.wimpy.show", level=character.wimpy_level))  # type: ignore[attr-defined]
    elif not is_uint(args[0]) or not 0 <= int(args[0]) <= character.hit_points_max // 2:
        character.message(character.t("commands.fight.wimpy.errors.range", max=character.hit_points_max // 2))
    else:
        character.wimpy_level = int(args[0])  # type: ignore[attr-defined]
        character.message(character.t("commands.fight.wimpy.set", level=int(args[0])))


@command("group")
def group_cmd(character: Creature, *args: str) -> None:
    """Il gruppo: senza nome elenca i membri; con un nome di chi ti segue lo accoglie o lo caccia."""
    ch = character
    if not args:
        if not ch.grouped:
            ch.message(ch.t("commands.fight.group.errors.none"))
            return
        leader = ch.following if ch.following and ch.grouped else ch
        head = leader.group_name
        lines = [ch.t("commands.fight.group.player.header_named", name=head) if head else ch.t("commands.fight.group.player.header")]
        for m in (leader, *leader.followers):
            if m.grouped:
                pct = lambda cur, mx: round(cur / mx * 100) if mx else 100  # noqa: E731
                lines.append(ch.t("commands.fight.group.player.member", name=m.name, head="*" if m is leader else " ",
                                  hp=pct(m.hit_points_current, m.hit_points_max), mana=pct(m.mana_current, m.mana_max),
                                  move=pct(m.move_current, m.move_max)))
        ch.tell(*lines)
        return
    word = args[0].lower()
    who = next((c for c in ch.room.characters_present if c.name.lower().startswith(word)), None)
    if who is None:
        ch.message(ch.t("commands.fight.group.errors.nobody"))
    elif ch.following:
        ch.message(ch.t("commands.fight.group.errors.not_head"))
    elif who is not ch and who.following is not ch:
        ch.message(ch.t("commands.fight.group.errors.must_follow", target=who.name))
    elif who.grouped:
        who.grouped = False
        ch.qrm(to_me="commands.fight.group.player.kicked", to_target=(who, "commands.fight.group.target.kicked"),
               to_room="commands.fight.group.room.kicked")
    else:
        who.grouped = ch.grouped = True
        ch.qrm(to_me="commands.fight.group.player.joined", to_target=(who, "commands.fight.group.target.joined"),
               to_room="commands.fight.group.room.joined")
        if not ch.group_name and ch.followers:  # primo gruppo: un nome a caso
            ch.group_name = random.choice(GROUP_NAMES)
            ch.message(ch.t("commands.fight.group.player.formed", name=ch.group_name))


GROUP_NAMES = ("The Seekers", "The Subclan of Harpers", "The Farwalkers", "The God Squad", "The Vampire Slayers",
               "The Nobody Crew", "The Dragon Hunters")
"""I nomi a caso per un gruppo nuovo."""


@command("gname")
def gname_cmd(character: Creature, *args: str) -> None:
    """Dai un nome al tuo gruppo: serve essere capogruppo con almeno un altro giocatore."""
    ch = character
    if ch.following or not ch.grouped:
        ch.message(ch.t("commands.fight.gname.errors.not_head"))
    elif not any(f.grouped and not f.is_mob for f in ch.followers):
        ch.message(ch.t("commands.fight.gname.errors.alone"))
    else:
        ch.group_name = " ".join(args)
        ch.message(ch.t("commands.fight.gname.player.set", name=ch.group_name))
