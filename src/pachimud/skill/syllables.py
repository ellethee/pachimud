"""Le parole di potere: chi non e' della stessa razza sente sillabe."""

SYLLABLES: tuple[tuple[str, str], ...] = (
    (" ", " "), ("ar", "abra"), ("au", "kada"), ("bless", "fido"), ("blind", "nose"), ("bur", "mosa"), ("cu", "judi"),
    ("ca", "jedi"), ("de", "oculo"), ("en", "unso"), ("light", "dies"), ("lo", "hi"), ("mor", "zak"), ("move", "sido"),
    ("ness", "lacri"), ("ning", "illa"), ("per", "duda"), ("ra", "gru"), ("re", "candus"), ("son", "sabru"),
    ("se", "or"), ("tect", "infra"), ("tri", "cula"), ("ven", "nofo"),
    ("a", "a"), ("b", "b"), ("c", "q"), ("d", "e"), ("e", "z"), ("f", "y"), ("g", "o"), ("h", "p"), ("i", "u"),
    ("j", "y"), ("k", "t"), ("l", "r"), ("m", "w"), ("n", "i"), ("o", "a"), ("p", "s"), ("q", "d"), ("r", "f"),
    ("s", "g"), ("t", "h"), ("u", "j"), ("v", "z"), ("w", "x"), ("x", "n"), ("y", "l"), ("z", "k"),
)


def garble(name: str) -> str:
    """Il nome della magia in sillabe: come `say_spell` si scorre tutta la tabella senza fermarsi alla prima regola, con
    l'offset che avanza; un carattere che nessuna regola riconosce (cifre, apostrofi) si salta."""
    text, offset, out = name.lower(), 0, ""
    while offset < len(text):
        start = offset
        for original, new in SYLLABLES:
            if text.startswith(original, offset):
                out += new
                offset += len(original)
                if offset >= len(text):
                    break
        if offset == start:
            offset += 1
    return out
