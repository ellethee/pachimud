"""Le 13 categorie di `comandi` e a quale categoria appartiene ogni comando di PachiMud."""

from pachimud.character.creature import Creature
from pachimud.character.saving import max_level

from .registry import COMMANDS

CATEGORIES = tuple(range(1, 14))
"""1 informativi, 2 comunicazione, 3 movimento, 4 oggetti, 5 combattimento, 6 gruppi, 7 moduli speciali, 8 magia, 9 abilita',
10 poteri mentali, 11 sociali, 12 impostazione, 13 vari (i nomi stanno nel catalogo `commands.misc.commands.category`)."""

GROUP_CATEGORY: dict[str, int] = {
    "explore": 1, "stats": 1, "help": 1, "players": 1, "channels": 2, "socials": 2, "boards": 2, "mail": 2,
    "movement": 3, "position": 3, "exits": 4, "actions": 4, "shop": 4, "bank": 4, "fight": 5, "skills": 9,
    "social_actions": 11, "wild": 1, "settings": 12, "leveling": 13, "reception": 13, "session": 13, "misc": 13, "general": 13,
    "wiz": 13, "admin": 13, "clan": 7,
}
"""Categoria di default per gruppo (modulo) del comando."""

COMMAND_CATEGORY: dict[str, int] = {
    **dict.fromkeys(("news", "credits", "info", "wizlist", "world", "levels", "report", "commands", "experience", "colors",
                     "channels", "followers", "compare", "light"), 1),
    **dict.fromkeys(("gtell", "gwho", "telepathy"), 2), "run": 3, "land": 3, "leave": 3,
    **dict.fromkeys(("junk", "split", "carve", "tan", "steal"), 4),
    **dict.fromkeys(("group", "gname", "order", "assist", "follow", "unfollow", "guard"), 6),
    **dict.fromkeys(("cast", "memorize", "recall", "allspells"), 8),
    **dict.fromkeys(("mind", "esp", "blast", "aura", "psinvis", "flame", "shield", "hypnotize", "scry", "adrenalize",
                     "canibalize", "doorway", "portal", "summon", "meditate", "great"), 10),
    **dict.fromkeys(("brief", "compact", "set", "resize", "alias", "prompt", "title", "language", "afk"), 12),
    **dict.fromkeys(("highfive", "insult", "pray", "pose"), 11),
}
"""Eccezioni al default di gruppo, per nome canonico del comando."""


def category_of(name: str) -> int:
    """Categoria del comando `name` (anche un alias): 13 se non e' classificato."""
    func = COMMANDS[name]
    return COMMAND_CATEGORY.get(func.name, GROUP_CATEGORY.get(func.group, 13))


def command_names(character: Creature, category: int = 0) -> list[str]:
    """Nomi (alias compresi) dei comandi che `character` puo' usare, di `category` (0 = tutte), nell'ordine alfabetico."""
    level = max_level(character)
    return sorted(
        n for n, f in COMMANDS.items()
        if not getattr(f, "internal", False) and getattr(f, "min_level", 0) <= level and n[:1].isalnum()
        and (category == 0 or category_of(n) == category)
    )


def columns(names: list[str], width: int = 26, count: int = 3) -> list[str]:
    """Dispone `names` in `count` colonne larghe `width` (per riga, da sinistra a destra)."""
    return ["".join(f"{n:<{width}}" for n in names[i : i + count]) for i in range(0, len(names), count)]
