"""Le 13 categorie di `comandi` e a quale categoria appartiene ogni comando di PachiMud."""

from pachimud.character.creature import Creature
from pachimud.character.saving import max_level
from pachimud.config.presentation import presentation

from .registry import COMMANDS

CATEGORIES = tuple(range(1, 14))
"""1 informativi, 2 comunicazione, 3 movimento, 4 oggetti, 5 combattimento, 6 gruppi, 7 moduli speciali, 8 magia, 9 abilita',
10 poteri mentali, 11 sociali, 12 impostazione, 13 vari (i nomi stanno nel catalogo `commands.misc.commands.category`; il
comando di ciascuna sta in `tables/presentation.yaml`)."""


def category_of(name: str) -> int:
    """Categoria del comando `name` (anche un alias): 13 se non e' classificato."""
    func = COMMANDS[name]
    table = presentation.command_categories
    return func.category or table.commands.get(func.name, table.groups.get(func.group, 13))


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
