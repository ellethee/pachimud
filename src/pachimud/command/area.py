"""`area` (manuale del giocatore 1.3.2): `area lista` elenca le zone di gioco, `area info` dice in quale ti trovi."""

from typing import Any, cast

from pachimud.character.creature import Creature
from pachimud.hooks import AREA_INFOS

from .registry import command

GROUP = "explore"
GROUP_DESCRIPTION = "Esplorazione"
P = f"commands.{GROUP}.area"


@command("area")
def area(character: Creature, *words: str) -> None:
    """Le aree di gioco: `area lista` le elenca, `area info` dice dove sei.
    usage: area <lista|info>
    """
    sub = words[0].lower() if words else ""
    if sub and "lista".startswith(sub):
        _list(character)
    elif sub and "info".startswith(sub):
        _info(character)
    else:
        character.message(character.t(f"{P}.usage"))


def _list(ch: Creature) -> None:
    """`area lista`: nome, autore e livello di ogni zona di gioco (`prototypes_only` escluse)."""
    zones = [z for z in cast(Any, ch.srv).zone_manager.zones.values() if z.enabled and not z.prototypes_only]
    lines = [ch.t(f"{P}.list.header")]
    lines += [f"# {z.name:<40} | {z.builder:^14} | {z.difficulty or '-':>8}" for z in sorted(zones, key=lambda z: z.name.lower())]
    ch.tell(*lines)


def _info(ch: Creature) -> None:
    """`area info`: la zona in cui ti trovi, il livello previsto, il reset e la lingua dei mob (le estensioni, es. la wilderness, possono rispondere al suo posto: `area_info`)."""
    for answer in list(AREA_INFOS.values()):
        if (lines := answer(ch)) is not None:
            ch.tell(*lines)
            return
    zone = ch.room.zone
    if zone is None:
        ch.message(ch.t(f"{P}.info.none"))
        return
    ch.tell(
        ch.t(f"{P}.info.zone", name=zone.name),
        ch.t(f"{P}.info.level", level=zone.difficulty or "-"),
        ch.t(f"{P}.info.reset.{zone.reset_mode.name.lower()}"),
        ch.t(f"{P}.info.language.{'common' if zone.civilized else 'own'}"),
        ch.t(f"{P}.info.author", author=zone.builder or "-"),
    )
