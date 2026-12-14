"""Il parser dei comandi non deve fallire su input con apostrofi."""


def test_parse_apostrophe_does_not_raise() -> None:
    from pachimud.command.parser import parse

    from pachimud.command import discover_commands
    from pachimud.command.registry import COMMANDS

    discover_commands()
    func, args = parse("look dell'orco")
    assert func is COMMANDS["look"] and args == ["dell'orco"]


def test_d5_italian_apostrophes_are_kept() -> None:
    from pachimud.command.parser import tokenize

    assert tokenize("say Ecco l'amico dell'orco") == ["say", "Ecco", "l'amico", "dell'orco"]
    assert tokenize("tell luca ciao c'e' qualcuno?") == ["tell", "luca", "ciao", "c'e'", "qualcuno?"]
    assert tokenize("cast 'magic missile' orco") == ["cast", "magic missile", "orco"]
    assert tokenize('alias "a b" look') == ["alias", "a b", "look"]
    assert tokenize("' ciao dell' orco") == ["'", "ciao", "dell'", "orco"]


def test_abbreviations_skip_commands_above_level() -> None:
    """D20: un mortale che scrive `di`, `be`, `no`, `fr` non ottiene un comando da immortale."""
    from pachimud.command import discover_commands
    from pachimud.command.parser import parse

    discover_commands()
    for abbr in ("di", "be", "no", "fr"):
        func, _ = parse(abbr, 1)
        assert func is None or func.min_level <= 1, abbr
        assert parse(abbr)[0] is not None
    assert parse("disconnect", 1)[0] is not None  # il nome esatto resta risolto (errore di livello)
