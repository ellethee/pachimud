"""Forme e soffi: `return` (torna alla forma di prima dopo `polymorph self`) e `breath`."""

from __future__ import annotations

from random import choice

from pachimud.character.control import release_control
from pachimud.character.creature import Creature
from pachimud.character.saving import is_immortal
from pachimud.common.helpers.target import get_character_target
from pachimud.fight.breath import _BREATHS, breath_list, breathe
from pachimud.fight.combat import check_peaceful, set_wait, violence_pulses
from pachimud.skill.effects import revert_affect
from pachimud.skill.polymorph import AFFECT

from .registry import command
from pachimud.fight.combat import stop_all_fighting_with
from pachimud.fight.combat import stop_fighting

GROUP = "fight"
GROUP_DESCRIPTION = "Combattimento"


@command("return")
def return_cmd(character: Creature, *_: str) -> None:
    """Torna alla forma originale dopo `polymorph self` (non mentre si combatte, salvo gli immortali), o al proprio corpo
    dopo `switch`."""
    ch = character
    owner = ch.player
    if getattr(owner, "puppet", None) is ch:

        stop_all_fighting_with(ch)
        ch.fighting = None
        owner.stop_snoop()  # chi spiava l'immortale smette
        release_control(ch)
        owner.tell(owner.t("commands.wiz.return.done"))
    elif not ch.is_affected(AFFECT):
        ch.message(ch.t("fight.shape.not_changed"))
    elif ch.fighting is not None and not is_immortal(ch):
        ch.message(ch.t("fight.shape.fighting"))
    else:
        if ch.fighting is not None:

            stop_fighting(ch)
        ch.qrm(to_me="fight.shape.back", to_room="fight.shape.back_room")
        revert_affect(ch, AFFECT)


@command("breath")
def breath_cmd(character: Creature, *words: str) -> None:
    """Soffia su un bersaglio (o su chi combatte): lo puo' fare solo chi ha un soffio (un mob, o chi ne ha preso la forma)."""
    ch = character
    names, cost = breath_list(ch)
    if check_peaceful(ch, "fight.breath.peaceful"):
        return
    if not names:
        ch.message(ch.t("fight.breath.none"))
        return
    victim = get_character_target(ch, words[0]) if words else None
    victim = victim or ch.fighting
    if victim is None:
        ch.message(ch.t("fight.breath.who"))
        return
    func = _BREATHS.get(choice(names))
    if ch.mana_current <= -3 * cost:
        func = None
    breathe(ch, victim, cost, func)
    set_wait(ch, violence_pulses(ch) * 2)
