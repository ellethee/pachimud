"""Le categorie di creature (animali, persone...), per le abilita' `consider <tipo>`, il bonus del `backstab` e le magie che valgono solo su alcune.

Qui ci sono solo i nomi delle categorie; di quali categorie e' una razza lo dice `kinds:` nel suo YAML (`races/<id>.yaml`)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, get_args

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

Kind = Literal["animal", "veggie", "demon", "reptile", "undead", "giant", "people", "other"]
KINDS: tuple[Kind, ...] = get_args(Kind)


def is_kind(creature: Creature, kind: str) -> bool:
    """`creature` ha una razza della categoria `kind` (una di `KINDS`); senza razza, di nessuna."""
    race = creature.race_def
    return race is not None and kind in race.kinds
