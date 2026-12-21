import re
from pachimud.common.helpers.numbers import is_uint

ANSI_RESET = "\x1b[0m"

_BASIC_16: dict[str, str] = {
    "x": ANSI_RESET,
    "d": "\x1b[30m",
    "r": "\x1b[31m",
    "g": "\x1b[32m",
    "y": "\x1b[33m",
    "b": "\x1b[34m",
    "m": "\x1b[35m",
    "c": "\x1b[36m",
    "w": "\x1b[37m",
    "D": "\x1b[1;30m",
    "R": "\x1b[1;31m",
    "G": "\x1b[1;32m",
    "Y": "\x1b[1;33m",
    "B": "\x1b[1;34m",
    "M": "\x1b[1;35m",
    "C": "\x1b[1;36m",
    "W": "\x1b[1;37m",
}

_CUBE_STEPS = (0, 95, 135, 175, 215, 255)
"""Valore (0-255) di ciascuno dei 6 livelli per componente del cubo colori xterm256 (indici 16-231)."""

_BASE16_RGB: tuple[tuple[int, int, int], ...] = (
    (0, 0, 0),
    (128, 0, 0),
    (0, 128, 0),
    (128, 128, 0),
    (0, 0, 128),
    (128, 0, 128),
    (0, 128, 128),
    (192, 192, 192),
    (128, 128, 128),
    (255, 0, 0),
    (0, 255, 0),
    (255, 255, 0),
    (0, 0, 255),
    (255, 0, 255),
    (0, 255, 255),
    (255, 255, 255),
)
"""RGB standard dei primi 16 indici xterm256 (gli stessi 16 colori di `_BASIC_16`, in ordine ANSI)."""


def _xterm256_to_rgb(index: int) -> tuple[int, int, int]:
    """RGB (0-255 per componente) del colore xterm256 `index` (0-255).

    0-15: la palette ANSI di base. 16-231: cubo 6x6x6. 232-255: rampa di 24 grigi.
    """
    if index < 16:
        return _BASE16_RGB[index]
    if index < 232:
        cube_index = index - 16
        r, g, b = cube_index // 36, (cube_index // 6) % 6, cube_index % 6
        return _CUBE_STEPS[r], _CUBE_STEPS[g], _CUBE_STEPS[b]
    gray = 8 + (index - 232) * 10
    return gray, gray, gray


_NAMED_RGB: dict[str, tuple[int, int, int]] = {
    # Rosa
    "pink": (255, 192, 203),
    "lightpink": (255, 182, 193),
    "hotpink": (255, 105, 180),
    "deeppink": (255, 20, 147),
    "palevioletred": (219, 112, 147),
    "mediumvioletred": (199, 21, 133),
    # Rossi
    "lightsalmon": (255, 160, 122),
    "salmon": (250, 128, 114),
    "darksalmon": (233, 150, 122),
    "lightcoral": (240, 128, 128),
    "indianred": (205, 92, 92),
    "crimson": (220, 20, 60),
    "firebrick": (178, 34, 34),
    "darkred": (139, 0, 0),
    "red": (255, 0, 0),
    # Arancioni
    "orangered": (255, 69, 0),
    "tomato": (255, 99, 71),
    "coral": (255, 127, 80),
    "darkorange": (255, 140, 0),
    "orange": (255, 165, 0),
    # Gialli
    "yellow": (255, 255, 0),
    "lightyellow": (255, 255, 224),
    "lemonchiffon": (255, 250, 205),
    "lightgoldenrodyellow": (250, 250, 210),
    "papayawhip": (255, 239, 213),
    "moccasin": (255, 228, 181),
    "peachpuff": (255, 218, 185),
    "palegoldenrod": (238, 232, 170),
    "khaki": (240, 230, 140),
    "darkkhaki": (189, 183, 107),
    "gold": (255, 215, 0),
    # Marroni
    "cornsilk": (255, 248, 220),
    "blanchedalmond": (255, 235, 205),
    "bisque": (255, 228, 196),
    "navajowhite": (255, 222, 173),
    "wheat": (245, 222, 179),
    "burlywood": (222, 184, 135),
    "tan": (210, 180, 140),
    "rosybrown": (188, 143, 143),
    "sandybrown": (244, 164, 96),
    "goldenrod": (218, 165, 32),
    "darkgoldenrod": (184, 134, 11),
    "peru": (205, 133, 63),
    "chocolate": (210, 105, 30),
    "saddlebrown": (139, 69, 19),
    "sienna": (160, 82, 45),
    "brown": (165, 42, 42),
    "maroon": (128, 0, 0),
    # Verdi
    "darkolivegreen": (85, 107, 47),
    "olive": (128, 128, 0),
    "olivedrab": (107, 142, 35),
    "yellowgreen": (154, 205, 50),
    "limegreen": (50, 205, 50),
    "lime": (0, 255, 0),
    "lawngreen": (124, 252, 0),
    "chartreuse": (127, 255, 0),
    "greenyellow": (173, 255, 47),
    "springgreen": (0, 255, 127),
    "mediumspringgreen": (0, 250, 154),
    "lightgreen": (144, 238, 144),
    "palegreen": (152, 251, 152),
    "darkseagreen": (143, 188, 143),
    "mediumaquamarine": (102, 205, 170),
    "mediumseagreen": (60, 179, 113),
    "seagreen": (46, 139, 87),
    "forestgreen": (34, 139, 34),
    "green": (0, 128, 0),
    "darkgreen": (0, 100, 0),
    # Ciano
    "aqua": (0, 255, 255),
    "cyan": (0, 255, 255),
    "lightcyan": (224, 255, 255),
    "paleturquoise": (175, 238, 238),
    "aquamarine": (127, 255, 212),
    "turquoise": (64, 224, 208),
    "mediumturquoise": (72, 209, 204),
    "darkturquoise": (0, 206, 209),
    "lightseagreen": (32, 178, 170),
    "cadetblue": (95, 158, 160),
    "darkcyan": (0, 139, 139),
    "teal": (0, 128, 128),
    # Blu
    "lightsteelblue": (176, 196, 222),
    "powderblue": (176, 224, 230),
    "lightblue": (173, 216, 230),
    "skyblue": (135, 206, 235),
    "lightskyblue": (135, 206, 250),
    "deepskyblue": (0, 191, 255),
    "dodgerblue": (30, 144, 255),
    "cornflowerblue": (100, 149, 237),
    "steelblue": (70, 130, 180),
    "royalblue": (65, 105, 225),
    "blue": (0, 0, 255),
    "mediumblue": (0, 0, 205),
    "darkblue": (0, 0, 139),
    "navy": (0, 0, 128),
    "midnightblue": (25, 25, 112),
    # Viola / magenta
    "lavender": (230, 230, 250),
    "thistle": (216, 191, 216),
    "plum": (221, 160, 221),
    "violet": (238, 130, 238),
    "orchid": (218, 112, 214),
    "fuchsia": (255, 0, 255),
    "magenta": (255, 0, 255),
    "mediumorchid": (186, 85, 211),
    "mediumpurple": (147, 112, 219),
    "blueviolet": (138, 43, 226),
    "darkviolet": (148, 0, 211),
    "darkorchid": (153, 50, 204),
    "darkmagenta": (139, 0, 139),
    "purple": (128, 0, 128),
    "indigo": (75, 0, 130),
    "darkslateblue": (72, 61, 139),
    "slateblue": (106, 90, 205),
    "mediumslateblue": (123, 104, 238),
    "rebeccapurple": (102, 51, 153),
    # Bianchi / grigi
    "white": (255, 255, 255),
    "snow": (255, 250, 250),
    "honeydew": (240, 255, 240),
    "mintcream": (245, 255, 250),
    "azure": (240, 255, 255),
    "aliceblue": (240, 248, 255),
    "ghostwhite": (248, 248, 255),
    "whitesmoke": (245, 245, 245),
    "seashell": (255, 245, 238),
    "beige": (245, 245, 220),
    "oldlace": (253, 245, 230),
    "floralwhite": (255, 250, 240),
    "ivory": (255, 255, 240),
    "antiquewhite": (250, 235, 215),
    "linen": (250, 240, 230),
    "lavenderblush": (255, 240, 245),
    "mistyrose": (255, 228, 225),
    "gainsboro": (220, 220, 220),
    "lightgray": (211, 211, 211),
    "lightgrey": (211, 211, 211),
    "silver": (192, 192, 192),
    "darkgray": (169, 169, 169),
    "darkgrey": (169, 169, 169),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "dimgray": (105, 105, 105),
    "dimgrey": (105, 105, 105),
    "lightslategray": (119, 136, 153),
    "slategray": (112, 128, 144),
    "darkslategray": (47, 79, 79),
    "black": (0, 0, 0),
}
"""Nomi di colore standard (CSS3/SVG), ciascuno risolto al più vicino colore xterm256 in `_NAMED_COLORS`."""


def _nearest_xterm256(rgb: tuple[int, int, int]) -> int:
    """L'indice xterm256 (0-255) il cui RGB è più vicino (distanza euclidea) a `rgb`."""
    r, g, b = rgb
    return min(
        range(256),
        key=lambda index: sum((a - b) ** 2 for a, b in zip(_xterm256_to_rgb(index), (r, g, b))),
    )


_NAMED_COLORS: dict[str, int] = {name: _nearest_xterm256(rgb) for name, rgb in _NAMED_RGB.items()}
"""Nome di colore -> indice xterm256 più vicino, calcolato una volta sola all'import."""

_ATTRIBUTES: dict[str, str] = {
    "bold": "\x1b[1m",
    "dim": "\x1b[2m",
    "italic": "\x1b[3m",  # Mudlet lo renderizza nativamente
    "underline": "\x1b[4m",
    "blink": "\x1b[5m",  # Ricorda: in Mudlet fa corsivo di default!
    "reverse": "\x1b[7m",
    "strike": "\x1b[9m",
}
"""Attributi di testo SGR indipendenti dal colore — namespace separato da `_NAMED_COLORS`
(nessuno di questi nomi è anche un colore, quindi non c'è ambiguità)."""

_TAG_RE = re.compile(r"\{([^{}]+)\}")
_DOLLAR_C_RE = re.compile(r"\$c(\d\d)(\d\d)")
_LETTERS = "drgybmcwDRGYBMCW"
"""I 16 colori (00-15) come lettere della palette base, nello stesso ordine."""


def _dollar_c(m: re.Match[str]) -> str:
    """`$cSSTT`: sfondo SS, testo TT. Lo sfondo (00-07) conta solo con un testo chiaro (08-15);
    `$c0007` e' il colore predefinito (reset). Con numeri fuori scala il testo resta com'e'."""
    bg, fg = int(m.group(1)), int(m.group(2))
    if bg > 7 or fg > 15:
        return m.group(0)
    if fg == 7 and bg == 0:
        return "{x}"
    return "{x}{" + _LETTERS[fg] + "}" + (f"{{b{bg}}}" if bg and fg >= 8 else "")


def _resolve_tag(tag: str) -> str | None:
    """Il codice ANSI per `tag` (il contenuto tra `{` e `}`), o `None` se `tag` non è riconosciuto.

    Forme supportate: una lettera della palette base a 16 colori (`r`, `R`, `x`, ...); un numero
    0-255 per un colore di primo piano xterm256 (`{123}`); `b` seguito da un numero 0-255 per lo
    sfondo xterm256 (`{b123}`); un nome della palette CSS/SVG risolto al colore xterm256 più
    vicino (`{orange}`); un attributo di testo (`{bold}`, `{blink}`, `{strike}`).
    """
    if tag in _BASIC_16:
        return _BASIC_16[tag]
    if is_uint(tag):
        index = int(tag)
        if index <= 255:
            return f"\x1b[38;5;{index}m"
    elif tag[0] == "b" and is_uint(tag[1:]):
        index = int(tag[1:])
        if index <= 255:
            return f"\x1b[48;5;{index}m"
    if tag in _NAMED_COLORS:
        return f"\x1b[38;5;{_NAMED_COLORS[tag]}m"
    if tag in _ATTRIBUTES:
        return _ATTRIBUTES[tag]
    return None


def _is_close(tag: str) -> bool:
    """True per `!nome` con `nome` un tag di colore/attributo (non `x`): chiude l'ultimo `{nome}` aperto."""
    return tag.startswith("!") and tag[1:] != "x" and _resolve_tag(tag[1:]) is not None


def is_color_tag(tag: str) -> bool:
    """True se `tag` (senza graffe) e' un codice colore o attributo noto a `colorize`, o la sua chiusura `!tag`."""
    return _resolve_tag(tag) is not None or _is_close(tag)


def _category(tag: str) -> str:
    """`bg` (`b123`), `attr` (`bold`...) o `fg`: ogni categoria ha il proprio valore attivo."""
    return "bg" if tag[0] == "b" and is_uint(tag[1:]) else "attr" if tag in _ATTRIBUTES else "fg"


def _state(stack: list[tuple[str, str, str]]) -> str:
    """Codici ANSI dello stato descritto da `stack`: ultimo primo piano, ultimo sfondo e tutti gli attributi aperti."""
    last = {cat: code for _, cat, code in stack if cat != "attr"}
    attrs = dict.fromkeys(code for _, cat, code in stack if cat == "attr")
    return last.get("fg", "") + last.get("bg", "") + "".join(attrs)


_ESC_BRACE, _ESC_DOLLAR = "\ue000", "\ue001"
"""Segnaposto (area d'uso privato di Unicode) per le `{` e i `$c` scritti da un giocatore: `colorize` non li legge come
codici e li rimette com'erano."""


def escape_colors(text: str) -> str:
    """Rende inerti `{...}` e `$cSSTT` in un testo scritto da un giocatore: `colorize` li mostrera' alla lettera (niente
    colori, `{blink}`, `{reverse}` o messaggi di sistema falsi). Si applica all'ingresso del testo, non ai messaggi del gioco."""
    return text.replace("{", _ESC_BRACE).replace("$c", _ESC_DOLLAR + "c")


def unescape_colors(text: str) -> str:
    """L'inverso di `escape_colors` (per i canali che non passano da `colorize`: GMCP, log)."""
    return text.replace(_ESC_BRACE, "{").replace(_ESC_DOLLAR, "$")


def strip_colors(text: str) -> str:
    """Il testo senza i tag colore (e senza `$cSSTT`), come lo leggerebbe chi non vede i colori: serve ai pacchetti GMCP."""

    def drop(m: re.Match[str]) -> str:
        tag = m.group(1)
        return "" if tag == "x" or _is_close(tag) or _resolve_tag(tag) is not None else m.group(0)

    return unescape_colors(_TAG_RE.sub(drop, _DOLLAR_C_RE.sub("", text)))


def colorize(text: str) -> str:
    """Sostituisce i tag `{...}` con i codici ANSI corrispondenti: una lettera della palette
    base (`{r}` rosso, `{R}` rosso brillante, `{x}` reset, ...), un numero 0-255 per un colore
    xterm256 di primo piano (`{123}`), `{b123}` per lo sfondo xterm256, un nome della palette
    CSS/SVG (`{orange}`, `{steelblue}`, ...) risolto al colore xterm256 più vicino, o un
    attributo di testo (`{bold}`, `{blink}`, `{strike}`). Un tag sconosciuto resta invariato.

    I tag si annidano come in HTML: `{!y}` chiude l'ultimo `{y}` aperto e ripristina quello che c'era
    prima (`{R}ciao {y}mario{!y} bello` -> "bello" torna rosso). Una chiusura senza apertura si ignora;
    `{x}` azzera tutto. Se è stata applicata almeno una sostituzione, aggiunge un reset finale per non
    far sanguinare colore/attributi sulla riga successiva (es. il prompt)."""
    stack: list[tuple[str, str, str]] = []  # (tag, categoria, codice ANSI) dei tag aperti

    def replace(m: re.Match[str]) -> str:
        tag = m.group(1)
        if tag == "x":
            stack.clear()
            return ANSI_RESET
        if _is_close(tag):
            for i in range(len(stack) - 1, -1, -1):
                if stack[i][0] == tag[1:]:
                    del stack[i]
                    return ANSI_RESET + _state(stack)
            return ""
        if (code := _resolve_tag(tag)) is None:
            return m.group(0)
        stack.append((tag, _category(tag), code))
        return code

    result = _TAG_RE.sub(replace, _DOLLAR_C_RE.sub(_dollar_c, text))
    changed = result != text
    result = unescape_colors(result)
    return result + ANSI_RESET if changed else result
