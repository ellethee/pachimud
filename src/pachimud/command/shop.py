"""Negozi: `buy`, `sell`, `list`, `value`, e il negoziante che non si lascia attaccare né fa magie in negozio."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from pachimud.character.creature import Creature
from pachimud.shop import keeper as shop

from .registry import command, command_interceptor

if TYPE_CHECKING:
    from .registry import CommandWithInfos

GROUP = "shop"
GROUP_DESCRIPTION = "Negozi"

ATTACKS = {"attack", "bash", "kick", "bellow", "blast", "warcry"}
"""I comandi con cui si attacca."""
MAGIC = {"cast", "recite", "use", "recall", "mind"}
"""I comandi magici che il negoziante non vuole in negozio (`cast`, `recite`, `use`, `recall`, `mind`)."""


def _trade(character: Creature, words: tuple[str, ...], action: Callable[[Creature, Creature, list[str]], None]) -> None:
    """Lo scambio con il negoziante della stanza; "non puoi farlo qui" se non c'e'."""
    if (keeper := shop.keeper_in_room(character)) is None:
        character.message(character.t("commands.shop.errors.not_here"))
        return
    action(keeper, character, list(words))


@command("buy")
def buy(character: Creature, *words: str) -> None:
    """Compra un oggetto dal negoziante (`buy 3*pane` ne compra tre).
    usage: buy [numero*]oggetto
    """
    _trade(character, words, shop.shopping_buy)


@command("sell")
def sell(character: Creature, *words: str) -> None:
    """Vende un oggetto al negoziante.
    usage: sell oggetto
    """
    _trade(character, words, shop.shopping_sell)


@command("list")
def list_cmd(character: Creature, *words: str) -> None:
    """Elenca cosa vende il negoziante e a che prezzo.
    usage: list
    """
    _trade(character, words, shop.shopping_list)


@command("value")
def value(character: Creature, *words: str) -> None:
    """Chiede al negoziante quanto pagherebbe un oggetto.
    usage: value oggetto
    """
    _trade(character, words, shop.shopping_value)


@command_interceptor
def keeper_intercepts(character: Creature, func: CommandWithInfos, args: list[str]) -> bool:
    """Il negoziante nella stanza (in qualunque stanza) rifiuta di essere attaccato e le magie."""
    if (keeper := shop.keeper_in_room(character, in_shop_room=False)) is None:
        return False
    if (proto := shop.shop_of(keeper)) is None:
        return False
    if func.name in ATTACKS and args and any(k.startswith(args[0].lower()) for k in getattr(keeper, "keywords", "").lower().split()):
        match proto.attacked_reaction:
            case "warn":
                shop.tell(keeper, character, "attacked_warn")
            case "insult":
                shop.tell(keeper, character, "attacked_insult")
        return True
    if func.name in MAGIC:
        shop.tell(keeper, character, "no_magic")
        return True
    return False
