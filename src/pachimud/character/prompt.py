"""Il prompt del giocatore: una maschera con `%h` (punti ferita) e simili."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.character.saving import is_immortal
from pachimud.hooks import PROMPT_TOKENS

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

DEFAULT = "H:%h M:%m V:%v> "
DEFAULT_IMMORTAL = "H:%h R:%R> "
PRESETS: dict[int, str] = {
    1: "hp:%h/%H mana:%m/%M mov:%v/%V xp:%x coin:%g %S %n:%c %N:%C> ",
    2: "H:%h V:%v> ",
    3: "H:%h M:%m V:%v> ",
    4: "H:%h/%H V:%v/%V> ",
    5: "H:%h/%H M:%m/%M V:%v/%V> ",
    6: "H:%h V:%v C:%C> ",
    7: "H:%h M:%m V:%v AN:%z/%Z C:%C> ",
    8: "H:%h V:%v AN:%z/%Z C:%C %S> ",
    9: "H:%h M:%m V:%v AN:%z/%Z C:%C %S> ",
    40: "H:%h R:%R> ",
    41: "H:%h R:%R i%iI+> ",
}
"""I prompt numerati: `prompt <n>`; da 40 in su solo per gli immortali."""
AFFECT_LETTERS = (
    ("FIRESHIELD", "F"), ("SANCTUARY", "S"), ("INVISIBLE", "I"), ("TRUE_SIGHT", "T"),
    ("PROT_ENERGY_DRAIN", "D"), ("ANTI_MAGIC_SHELL", "A"),
)
"""`%S`: una lettera per ogni protezione attiva, maiuscola se dura ancora piu' di un tick (`%s` mostra anche `-` per le spente)."""
CONDITIONS = ((100, "excellent"), (80, "scratched"), (60, "cut"), (40, "wounded"), (20, "bleeding"), (0, "gashed"))


def _condition(creature: Creature | None) -> str:
    """Condizione di chi combatte, a parole (`%C`/`%c`); `*` se non c'e'."""
    if creature is None or creature.hit_points_max <= 0:
        return "*"
    percent = 100 * creature.hit_points_current // creature.hit_points_max
    return next((word for limit, word in CONDITIONS if percent >= limit), "dying")


def _affects(ch: Creature, dashes: bool) -> str:
    """Le lettere delle protezioni attive (`%S`; con `dashes` -- `%s` -- un `-` per ogni spenta)."""
    out = ""
    for name, letter in AFFECT_LETTERS:
        ticks = ch.affects.get(name) if hasattr(ch, "affects") else None
        if ticks is not None or ch.is_affected(name):
            out += letter if (ticks or 2) > 1 else letter.lower()
        elif dashes:
            out += "-"
    return out


def expand(ch: Creature, mask: str) -> str:
    """Il prompt di `ch` secondo `mask` (`%%` e' un `%`; una lettera sconosciuta si lascia com'e')."""
    foe = ch.fighting
    tank = foe.fighting if foe else None
    exp_left = ""
    if isinstance(ch, Character):
        left = [cls.exp_to_next_level(ch.levels[cid], ch.experience) for cid, cls in ch.class_defs.items() if cid in ch.levels]
        exp_left = str(min(left)) if left else "0"
    values = {
        "H": ch.hit_points_max, "h": ch.hit_points_current, "M": ch.mana_max, "m": ch.mana_current,
        "V": ch.move_max, "v": ch.move_current, "G": getattr(ch, "bank_gold", 0), "g": getattr(ch, "gold", 0),
        "X": getattr(ch, "experience", 0), "x": exp_left,         "C": _condition(foe), "c": _condition(tank),
        "N": foe.name if foe else "<nessuno>", "n": tank.name if tank else "<nessuno>",
        "S": _affects(ch, False), "s": _affects(ch, True),
        "I": ch.name, "p": ch.t(f"prompt.position.{Position(ch.position).name.lower()}") if "%p" in mask else "",
        "R": ch.room.vnum if ch.room and is_immortal(ch) else "", "i": getattr(ch, "invis_level", 0) if is_immortal(ch) else 0,
    }
    values |= {letter: token(ch) for letter, token in list(PROMPT_TOKENS.items())}  # le lettere delle estensioni
    out: list[str] = []
    it = iter(mask)
    for char in it:
        if char != "%":
            out.append(char)
            continue
        code = next(it, "")
        out.append("%" if code == "%" else str(values[code]) if code in values else "%" + code)
    return "".join(out)


def mask_for(ch: Creature) -> str:
    """La maschera scelta dal giocatore, o quella predefinita (per gli immortali un'altra)."""
    return getattr(ch, "prompt", "") or (DEFAULT_IMMORTAL if is_immortal(ch) else DEFAULT)
