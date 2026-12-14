"""F10.11 lotto A: taverne (`menu`, `consumo`, `offro`) sopra ai prodotti del negoziante."""

from test_shop import player, world

from pachimud.command import discover_commands
from pachimud.command.registry import COMMANDS

discover_commands()


def _tavern(hold: bool = True):  # noqa: ANN202
    w, room, keeper = world()
    room.flags = ["TAVERN"] if hold else []
    return w, room, keeper


def test_menu_mostra_il_piatto_del_giorno_e_il_prezzo() -> None:
    w, room, _ = _tavern()
    c, said = player(w, room)
    COMMANDS["menu"](c)
    assert "commands.tavern.menu.dish" in said[0] and "'price': 11" in said[0] and "il pane" in said[0]


def test_fuori_da_una_taverna_non_si_serve() -> None:
    w, room, _ = _tavern(hold=False)
    c, said = player(w, room, hunger=3, thirst=3)
    COMMANDS["menu"](c)
    COMMANDS["meal"](c)
    assert all(s.startswith("commands.tavern.errors.not_here") for s in said) and len(said) == 2 and c.gold == 100 and c.hunger == 3


def test_consumo_paga_e_sazia_fame_e_sete() -> None:
    w, room, keeper = _tavern()
    c, said = player(w, room, hunger=3, thirst=2)
    COMMANDS["meal"](c, "pasto")
    assert (c.gold, keeper.gold, c.hunger, c.thirst) == (89, 1011, 24, 24)


def test_consumo_senza_soldi_non_fa_nulla() -> None:
    w, room, _ = _tavern()
    c, said = player(w, room, gold=5, hunger=3, thirst=3)
    COMMANDS["meal"](c)
    assert "commands.tavern.errors.no_money" in said[-1] and (c.gold, c.hunger) == (5, 3)


def test_senza_negoziante_non_c_e_piatto() -> None:
    w, room, keeper = _tavern()
    room.characters_present.remove(keeper)
    c, said = player(w, room)
    COMMANDS["menu"](c)
    assert said[-1].startswith("commands.tavern.errors.no_dish")


def test_offro_pasto_e_bere_a_un_altro_personaggio() -> None:
    w, room, _ = _tavern()
    c, said = player(w, room, gold=100)
    other, _ = player(w, room, hunger=2, thirst=2)
    other.name = "Ugo"
    COMMANDS["treat"](c, "bere", "ugo")
    assert (c.gold, other.thirst, other.hunger) == (89, 24, 2)
    COMMANDS["treat"](c, "pasto", "ugo")
    assert (c.gold, other.thirst, other.hunger) == (78, 24, 24)
    COMMANDS["treat"](c, "pasto", "nessuno")
    COMMANDS["treat"](c, "vino", "ugo")
    assert c.gold == 78
