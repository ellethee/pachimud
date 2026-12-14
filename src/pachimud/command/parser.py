import re
from logging import getLogger

from .registry import COMMANDS

log = getLogger(__name__)


_TOKEN = re.compile(r"""\"([^\"]*)\"(?=\s|$)|'([^']*)'(?=\s|$)|(\S+)""")


def tokenize(command_line: str) -> list[str]:
    """Parola del comando + argomenti; raggruppa solo `"..."` e `'...'` che aprono e chiudono una parola (`cast 'magic missile'`):
    gli apostrofi dentro le parole (`l'amico`) restano, a differenza di `shlex`."""
    head, _, rest = command_line.partition(" ")
    return [head, *(a or b or c for a, b, c in _TOKEN.findall(rest))] if head else []


def parse(command_line: str, level: int | None = None):
    """Interpreta la riga; con `level` le abbreviazioni ignorano i comandi che richiedono un livello maggiore."""
    command_line = command_line.strip()
    if command_line[:1] in ("'", ":", ",", "?") and len(command_line) > 1 and not command_line[1].isspace():
        command_line = f"{command_line[0]} {command_line[1:]}"  # `'ciao`, `:sorride`, `,sorride`
    parts = tokenize(command_line)

    if not parts:
        log.info("No command parts found.")
        return None, []
    cmd, *args = parts
    cmd = cmd.lower()  # solo il comando: negli argomenti (say/tell) le maiuscole contano
    func = COMMANDS.get(cmd)

    if func is None:
        func = next(
            (r for n, r in COMMANDS.items() if n.lower().startswith(cmd) and (level is None or getattr(r, "min_level", 0) <= level)),
            None,
        )
        if func and getattr(func, "internal", False):
            log.info(f"Function {func.name} is internal, ignoring.")
            func = None
    return func, args
