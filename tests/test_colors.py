from pachimud.server.colors import ANSI_RESET, colorize, is_color_tag

R, Y, BOLD = "\x1b[1;31m", "\x1b[33m", "\x1b[1m"


def test_close_restores_previous_color() -> None:
    assert colorize("{R}ciao {y}mario{!y} bello") == f"{R}ciao {Y}mario{ANSI_RESET}{R} bello{ANSI_RESET}"


def test_close_without_previous_resets_everything() -> None:
    assert colorize("{y}a{!y}b") == f"{Y}a{ANSI_RESET}b{ANSI_RESET}"


def test_nested_attributes_and_colors_are_independent() -> None:
    out = colorize("{y}{bold}a{!bold}b")
    assert out == f"{Y}{BOLD}a{ANSI_RESET}{Y}b{ANSI_RESET}"


def test_unbalanced_close_is_ignored_and_x_clears_stack() -> None:
    assert colorize("a{!y}b") == "ab" + ANSI_RESET
    assert colorize("{y}{x}{!y}b") == f"{Y}{ANSI_RESET}b{ANSI_RESET}"


def test_text_without_tags_unchanged_and_unknown_tag_kept() -> None:
    assert colorize("niente") == "niente"
    assert colorize("{!nulla}") == "{!nulla}"


def test_close_is_a_color_tag() -> None:
    assert is_color_tag("!y") and is_color_tag("!bold") and not is_color_tag("!x") and not is_color_tag("!nulla")


def test_dollar_c_codes() -> None:
    """`$cSSTT` (sfondo SS, testo TT): il predefinito `$c0007` azzera, lo sfondo vale solo con testo chiaro, fuori scala resta."""
    assert colorize("$c0001rosso$c0007 fine") == "\x1b[0m\x1b[31mrosso\x1b[0m fine\x1b[0m"
    assert colorize("$c0409x") == "\x1b[0m\x1b[1;31m\x1b[48;5;4mx\x1b[0m"
    assert colorize("$c0401x") == "\x1b[0m\x1b[31mx\x1b[0m"  # sfondo ignorato con testo scuro
    assert colorize("$c0016 $c9900") == "$c0016 $c9900"


def test_player_text_cannot_inject_colors() -> None:
    """D24: il testo di un giocatore escapato e' mostrato alla lettera, i colori del messaggio di sistema restano."""
    from pachimud.server.colors import escape_colors

    evil = escape_colors("{blink}{R}ciao $c0415")
    assert colorize(f"{{y}}Pippo dice: {evil}") == f"{Y}Pippo dice: {{blink}}{{R}}ciao $c0415{ANSI_RESET}"
    assert colorize(evil) == "{blink}{R}ciao $c0415"
