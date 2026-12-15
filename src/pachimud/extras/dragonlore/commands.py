"""`dragonlore` (`consapevolezza`): studia la consapevolezza del drago da un saggio, o mostra a che punto sei."""

from __future__ import annotations

from pachimud.api import command
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.extras.dragonlore import service
from pachimud.spec.registry import spec_of

GROUP = "dragonlore"
GROUP_DESCRIPTION = "Draghi"
P = f"commands.{GROUP}"


@command("dragonlore", aliases=("consapevolezza",), min_position=Position.RESTING)
def dragonlore(character: Creature, *words: str) -> None:
    """Mostra la tua consapevolezza del drago; con `study`, in presenza di un saggio, la acquisisci.
    usage: dragonlore [study]
    """
    if not isinstance(character, Character) or "dragonlore" not in character.ext:
        return
    ch = character
    if not (words and words[0].lower() in ("study", "studia")):
        key = "aware" if service.is_aware(ch) else "unaware"
        ch.message(ch.t(f"{P}.status.{key}", slain=ch.ext["dragonlore"].slain, reduction=service.REDUCTION))
    elif not any(spec_of("mob", m) == "saggio_dei_draghi" for m in ch.room.characters_present if m is not ch):
        ch.message(ch.t(f"{P}.errors.no_sage"))
    else:
        result = service.learn(ch)
        ch.message(ch.t(f"{P}.study.{result}", fee=service.FEE, needed=service.SLAIN_NEEDED, reduction=service.REDUCTION))
