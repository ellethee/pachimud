"""Pelli e armature che `tan` ricava da un cadavere: il tipo di pelle dipende dalla razza e il
livello del morto (dimezzato per le razze piccole) da' la CA dell'oggetto."""

from __future__ import annotations

HIDES: dict[str, tuple[str, bool]] = {
    "human": ("human", True),
    "elf": ("elf", True), "gold_elf": ("elf", True), "wild_elf": ("elf", True), "half_elf": ("elf", True),
    "dwarf": ("dwarf", True), "halfling": ("halfling", True), "gnome": ("gnome", True), "drow": ("drow", True),
    "orc": ("orc", True), "half_orc": ("orc", True), "goblin": ("goblin", True), "hobgoblin": ("goblin", True),
    "zombie": ("rotting", True),
    "lizard": ("reptile", False), "wyvern": ("reptile", False), "snake": ("snake", False), "dragon": ("dragon", False),
    "troll": ("troll", False), "giant": ("giant", False), "half_giant": ("giant", False), "half_ogre": ("giant", False),
    "centipede": ("insect", False), "song_bird": ("feathery", True), "water_fowl": ("feathery", True),
}
"""Razza -> (tipo di pelle, il livello del morto vale la meta'); le razze che non ci sono danno `leather`."""

# oggetto -> (vnum del prototipo, CA in piu' dell'oggetto, bonus di CA in piu')
KINDS: dict[str, tuple[int, int, int]] = {
    "shield": (67, 1, 1), "jacket": (68, 5, 2), "boots": (69, -1, -1), "gloves": (70, -1, -1),
    "leggings": (71, 1, 1), "sleeves": (72, 1, 1), "helmet": (73, -1, -1), "bag": (14, 0, 0),
}
"""Cio' che si puo' fare con una pelle: (vnum, `acapply`, `acbonus`)."""


def hide_for(race_id: str) -> tuple[str, bool]:
    """Tipo di pelle (`human`, `dragon`...) e se il livello si dimezza."""
    return HIDES.get((race_id or "").lower(), ("leather", False))


def armor_values(level: int, halve: bool, kind: str, bonus: int) -> tuple[int, int]:
    """(CA dell'oggetto, bonus di CA) per `kind` dal `level` del morto: `lev/10` per entrambi, `bonus` in piu' al bonus (il `tan_bonus` della classe: ranger 1), poi
    la correzione del tipo; mai sotto zero. Una borsa non ha CA."""
    level = level // 2 if halve else level
    acapply = acbonus = level // 10
    acbonus += bonus
    acapply, acbonus = max(acapply, 0), max(acbonus, 0)
    _, d_apply, d_bonus = KINDS[kind]
    acapply, acbonus = max(acapply + d_apply, 0), max(acbonus + d_bonus, 0)
    return acapply, acbonus
