"""Le categorie di creature (animali, persone...), per le abilita' `consider <tipo>` e il bonus del `backstab`.

Gli id sono quelli delle razze di PachiMud (file in `races/`); quelli previsti ma che qui non esistono (demon, ghost...) restano
nell'elenco: un'estensione che aggiunge la razza ottiene subito la categoria."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

KINDS: dict[str, frozenset[str]] = {
    "animal": frozenset({"bat", "bear", "cat", "centipede", "dog", "fido", "fox", "lizard", "pig", "rabbit", "snake", "song_bird",
                         "water_fowl", "wolf", "predator", "fish", "bird", "herbiv", "reptile", "labrat", "roo", "insect",
                         "arachnid", "dinosaur", "primate", "horse"}),
    "veggie": frozenset({"parasite", "slime", "tree", "veggie", "vegman"}),
    "demon": frozenset({"demon", "devil"}),
    "reptile": frozenset({"dragon", "lizard", "snake", "wyvern", "reptile", "dinosaur", "trogman", "lizardman", "skexie"}),
    "undead": frozenset({"undead", "ghost", "vampire", "lich", "wight", "ghast", "spectre", "zombie", "skeleton", "ghoul"}),
    "giant": frozenset({"enfan", "goblin", "orc", "giant", "tytan", "troll", "draagdim", "half_orc", "half_ogre", "half_giant"}),
    "people": frozenset({"human", "elf", "drow", "dwarf", "dark_dwarf", "halfling", "gnome", "deep_gnome", "gold_elf", "wild_elf",
                         "sea_elf", "goblin", "orc", "half_dwarf", "half_gnome", "snake_man"}),
    "other": frozenset({"mflayer", "unique", "golem", "element", "planar", "lycanth"}),
}


def is_kind(creature: Creature, kind: str) -> bool:
    """`creature` appartiene alla categoria `kind` (`animal`, `veggie`, `demon`, `reptile`, `undead`, `giant`, `people`, `other`)."""
    return (creature.race_id or "").lower() in KINDS[kind]
