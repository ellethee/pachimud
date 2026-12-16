from typing import TYPE_CHECKING
from logging import getLogger
from typing import NamedTuple

from tabulate import tabulate

from .pager import paginate
from .registry import COMMANDS, GROUPS, CommandWithInfos, command

if TYPE_CHECKING:
    from pachimud.server.player import Player

log = getLogger(__name__)

GROUP = "help"
GROUP_DESCRIPTION = "Aiuto"

_local_commands: list[CommandWithInfos] = []
_help_tables: dict[str | None, str] = {}


def local_commands() -> list[CommandWithInfos]:
    """I comandi Python ordinati per gruppo e nome, calcolati una volta e messi in cache."""
    global _local_commands
    if _local_commands:
        return _local_commands
    _local_commands = []
    for cmd in sorted(list(set(COMMANDS.values())), key=lambda c: (c.group, c.name)):
        log.debug("Loading local command: %s", cmd)
        _local_commands.append(cmd)
    return _local_commands


def _group_description(player, group: str, fallback: str) -> str:
    """Descrizione del gruppo tradotta (`groups.<gruppo>`), altrimenti quella scritta nel modulo."""
    key = f"groups.{group}"
    return player.t(key) if player.server.i18n.has(key) else fallback or player.t("commands.help.help.errors.no_description")


def _command_help(player, cmd) -> list[str]:
    """Righe di aiuto di un comando: descrizione e uso da `commands.<nome>.*`, altrimenti dal docstring."""
    i18n = player.server.i18n
    key = f"commands.{cmd.group}.{cmd.name}.help"
    if not i18n.has(f"{key}.description"):
        key = f"commands.{cmd.group}.help"  # help comune a un gruppo (i social: un solo testo per tutti)
    lines = [f"{{G}}{cmd.name}:{{x}}"]
    lines.append(player.t(f"{key}.description", name=cmd.name) if i18n.has(f"{key}.description") else cmd.description or player.t("commands.help.help.errors.no_description"))
    if i18n.has(f"{key}.usage"):
        lines.append(f"{player.t('commands.help.help.player.usage')}: {player.t(f'{key}.usage', name=cmd.name)}")
    return lines


WIDTH = 80
"""Larghezza massima della tabella: sta in un terminale da 80 colonne."""
COLUMN_WIDTHS = (16, 50)
"""Larghezza massima del testo di ogni colonna (categoria, comandi): il resto va a capo nella cella."""
NBSP = "\u00a0"


def _command_label(cmd: CommandWithInfos) -> str:
    """`nome (alias, alias)`, con spazi non separabili cosi' a capo un comando non si spezza a meta'."""
    label = f"{cmd.name} ({', '.join(cmd.aliases)})" if cmd.aliases else cmd.name
    return label.replace(" ", NBSP)


def help_table(player) -> str:
    """Tabella delle categorie di comandi (in ordine alfabetico), con gli alias, nella lingua del giocatore (in cache per lingua).

    Le celle vanno a capo (`COLUMN_WIDTHS`) in modo che la tabella resti entro `WIDTH` colonne."""
    if table := _help_tables.get(player.language):
        return table
    rows = sorted(
        [_group_description(player, group, gdescription), ", ".join(_command_label(cmd) for cmd in cmds)]
        for group, (gdescription, cmds) in GROUPS.items()
    )
    headers = [player.t(f"commands.help.help.player.{h}") for h in ("description", "commands")]
    table = tabulate(rows, headers=headers, tablefmt="rounded_grid", maxcolwidths=list(COLUMN_WIDTHS))
    _help_tables[player.language] = "\n".join([player.t("commands.help.help.player.title"), table.replace(NBSP, " ")])
    return _help_tables[player.language]


class HelpEntry(NamedTuple):
    """Una voce di aiuto: un argomento dei cataloghi (`help/topics/*.yaml`) o un comando."""

    id: str
    title: str
    category: str
    keywords: tuple[str, ...]
    lines: list[str]

    def names(self) -> set[str]:
        """Tutti i nomi con cui la voce si chiama (minuscoli): id, titolo e parole chiave."""
        return {self.id.lower(), self.title.lower(), *(k.lower() for k in self.keywords)}


TOPIC_PREFIX = "help.topics."
"""Prefisso delle chiavi degli argomenti: `help.topics.<id>.title|category|keywords|text`."""


def topic_entries(player: "Player") -> list[HelpEntry]:
    """Gli argomenti di aiuto dei cataloghi, nella lingua del giocatore (con ripiego sulla lingua predefinita).

    Una voce per ogni `help.topics.<id>.title`; `keywords` e' un elenco separato da virgole, `text` un testo a piu' righe."""
    i18n = player.server.i18n
    ids = sorted({k[len(TOPIC_PREFIX):].split(".")[0] for lang in {player.language, i18n.default} for k in i18n.catalogs.get(lang, {})
                  if k.startswith(TOPIC_PREFIX)})
    entries = []
    for topic in ids:
        key = f"{TOPIC_PREFIX}{topic}"
        keywords = tuple(w.strip() for w in player.t(f"{key}.keywords").split(",") if w.strip())
        title = player.t(f"{key}.title")
        entries.append(HelpEntry(topic, title, player.t(f"{key}.category"), keywords,
                                 [f"{{G}}{title}{{x}}", *player.t(f"{key}.text").rstrip().split("\n")]))
    return entries


def command_entries(player: "Player") -> list[HelpEntry]:
    """Una voce per ogni comando: nome e alias come parole chiave, la categoria e' il suo gruppo."""
    return [HelpEntry(cmd.name, cmd.name, _group_description(player, cmd.group, cmd.group), (cmd.name, *cmd.aliases),
                      _command_help(player, cmd)) for cmd in local_commands()]


def all_entries(player: "Player") -> list[HelpEntry]:
    """Argomenti e comandi: a parita' di nome vince l'argomento (viene prima)."""
    return [*topic_entries(player), *command_entries(player)]


def find_entry(entries: list[HelpEntry], query: str) -> HelpEntry | None:
    """La voce chiamata `query`: prima il nome esatto (id, titolo o parola chiave), poi l'abbreviazione; `None` se non c'e'."""
    wanted = " ".join(query.lower().split())
    return (next((e for e in entries if wanted in e.names()), None)
            or next((e for e in entries if any(n.startswith(wanted) for n in e.names())), None))


def search_entries(entries: list[HelpEntry], text: str) -> list[HelpEntry]:
    """Le voci con `text` nel nome, nelle parole chiave o nella categoria (`caiuto`), in ordine alfabetico."""
    wanted = " ".join(text.lower().split())
    return sorted((e for e in entries if any(wanted in n for n in (*e.names(), e.category.lower()))), key=lambda e: e.title.lower())


@command("help")
async def help(character, name: str | None = None, *more: str) -> None:
    """Mostra l'aiuto generale, quello di un argomento o di un comando (`aiuto <voce>`, `?<voce>`).
    usage: help [voce]
    """
    player = character.player
    if not name:
        player.send_message(help_table(player))
    elif (entry := find_entry(all_entries(player), " ".join((name, *more)))) is not None:
        await paginate(character, entry.lines)
    else:
        player.send_message(player.t("commands.help.help.errors.no_help", command=" ".join((name, *more)).lower()))


@command("helpsearch")
def help_search(character, *words: str) -> None:
    """Cerca le voci di aiuto che contengono una stringa (`caiuto <stringa>`); senza stringa elenca le categorie.
    usage: helpsearch [stringa]
    """
    player = character.player
    entries = all_entries(player)
    if not words:
        categories = sorted({e.category for e in entries})
        player.send_message("\n".join([player.t("commands.help.helpsearch.player.categories"), ", ".join(categories)]))
        return
    text = " ".join(words)
    found = search_entries(entries, text)
    if not found:
        player.send_message(player.t("commands.help.helpsearch.errors.none", text=text))
        return
    player.send_message("\n".join([player.t("commands.help.helpsearch.player.found", text=text),
                                   *(f"  {e.title}" for e in found)]))
