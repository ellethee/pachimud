"""Bacheche e note: `write` su carta e penna o su una bacheca; `read`, `remove` e `look` di una
bacheca valgono solo davanti a una (come la `special` della bacheca, che vede i comandi prima di tutti)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.saving import max_level
from pachimud.messages.boards import store
from pachimud.object.object import Object

from .registry import async_command, command_interceptor
from pachimud.common.helpers.numbers import is_uint
from pachimud.common.helpers.tasks import spawn

if TYPE_CHECKING:
    from .registry import CommandWithInfos

GROUP = "boards"
GROUP_DESCRIPTION = "Bacheche e note"
P = f"commands.{GROUP}"
BOARD_WORDS = ("bacheca", "bollettino", "lavagna", "board", "bulletin")
"""Le parole con cui si guarda una bacheca (`look board`, come in `board_show_board`)."""
FILLER = ("on", "with", "su", "con")
"""Parole che `write` salta fra carta e penna."""


def board_in_room(ch: Creature) -> Object | None:
    """La prima bacheca nella stanza di `ch`."""
    return next((o for o in ch.room.objects_present if o.is_board), None)


def _id(board: Object) -> str:
    return getattr(board.proto, "board_id", "") or str(board.vnum)


def _find(items: list[Object], word: str) -> Object | None:
    """Il primo oggetto con una parola chiave che comincia per `word`."""
    word = word.lower()
    return next((o for o in items if any(k.startswith(word) for k in o.keywords.lower().split())), None)


@async_command("write")
async def write_cmd(character: Creature, *words: str) -> None:
    """Scrive su una bacheca (`write <titolo>`) o su un foglio con una penna (`write <foglio> <penna>`).
    usage: write <titolo> | write <foglio> <penna>
    """
    ch = character
    if not isinstance(ch, Character) or ch.player is None:
        return
    args = [w for w in words if w.lower() not in FILLER]
    paper = _find(ch.inventory, args[0]) if args else None
    pen = _find(ch.inventory, args[1]) if len(args) > 1 else None
    is_note = paper is not None and pen is not None and paper.proto.object_type == "NOTE" and pen.proto.object_type == "PEN"
    if (board := board_in_room(ch)) is not None and not is_note:  # la bacheca prende ogni `write`, ma carta e penna in mano valgono
        await _write_board(ch, board, " ".join(words))
    elif len(args) < 2:
        ch.message(ch.t(f"{P}.write.usage"))
    elif paper is None:
        ch.message(ch.t(f"{P}.errors.no_item", name=args[0]))
    elif pen is None:
        ch.message(ch.t(f"{P}.errors.no_item", name=args[1]))
    elif pen.proto.object_type != "PEN":
        ch.message(ch.t(f"{P}.errors.not_pen", object=pen.short_description))
    elif paper.proto.object_type != "NOTE":
        ch.message(ch.t(f"{P}.errors.not_paper", object=paper.short_description))
    elif paper.text:
        ch.message(ch.t(f"{P}.errors.already_written"))
    else:
        ch.room.echo(f"{P}.room.writes_note", exclude=[ch], player=ch.name)
        text = await ch.player.edit_text(ch.t(f"{P}.write.note_intro"), max_length=MAX_NOTE_LENGTH)
        if text:
            paper.state["text"] = text
            ch.dirty = True


MAX_NOTE_LENGTH = 1024
"""La lunghezza di una nota."""


async def _write_board(ch: Character, board: Object, title: str) -> None:
    """Controlli, editor e salvataggio nel DB."""
    proto, srv = board.proto, ch.srv
    boards = store(srv)
    await boards.ensure_loaded(srv)
    msgs = boards.messages(_id(board))
    title = title.strip()
    if max_level(ch) < proto.min_write_level:  # type: ignore[attr-defined]
        ch.message(ch.t(f"{P}.errors.write_level"))
    elif len(msgs) >= proto.max_messages:  # type: ignore[attr-defined]
        ch.message(ch.t(f"{P}.errors.full"))
    elif not title:
        ch.message(ch.t(f"{P}.write.no_title"))
    else:
        ch.room.echo(f"{P}.room.writes", exclude=[ch], player=ch.name)
        text = await ch.player.edit_text(ch.t(f"{P}.write.intro"), max_length=proto.max_length)  # type: ignore[union-attr,attr-defined]
        if text and len(boards.messages(_id(board))) < proto.max_messages:  # type: ignore[attr-defined]
            await boards.add(srv, _id(board), ch.name, title, text)
            ch.message(ch.t(f"{P}.write.stored"))


def _read_level(ch: Creature, board: Object) -> bool:
    return max_level(ch) >= board.proto.min_read_level  # type: ignore[attr-defined]


def _show(ch: Creature, board: Object) -> None:
    """`board_show_board`: l'elenco dei messaggi."""
    msgs = store(ch.srv).messages(_id(board))
    if not _read_level(ch, board):
        ch.tell(ch.t(f"{P}.show.confused"))
        ch.room.echo(f"{P}.room.confused_list", exclude=[ch], player=ch.name, player_gender=ch.gender)
        return
    ch.room.echo(f"{P}.room.studies", exclude=[ch], player=ch.name)
    lines = [ch.t(f"{P}.show.usage")]
    if not msgs:
        lines.append(ch.t(f"{P}.show.empty"))
    else:
        lines.append(ch.t(f"{P}.show.count_one" if len(msgs) == 1 else f"{P}.show.count", count=len(msgs)))
        lines += ["", ch.t(f"{P}.show.header"), "------------"]
        lines += [f"{i:<2d} : {m.author:<15} ({m.date:%d/%m/%Y}) -- {m.title}" for i, m in enumerate(msgs, 1)]
    ch.tell(*lines)


def _read(ch: Creature, board: Object, word: str) -> None:
    """`board_display_msg`: `read <n>` o `read all`."""
    msgs = store(ch.srv).messages(_id(board))
    if not msgs:
        ch.message(ch.t(f"{P}.show.empty_bang"))
        return
    numbers = range(1, len(msgs) + 1) if word == "all" else [int(word)]
    lines: list[str] = []
    for n in numbers:
        if not 1 <= n <= len(msgs):
            ch.message(ch.t(f"{P}.read.imagination"))
            return
        msg = msgs[n - 1]
        if _read_level(ch, board) or msg.author == ch.name:
            lines += ["", ch.t(f"{P}.read.header", number=n, date=f"{msg.date:%d/%m/%Y}", author=msg.author, title=msg.title),
                      "----------", msg.text]
        elif word != "all":
            ch.tell(ch.t(f"{P}.read.confused"))
            ch.room.echo(f"{P}.room.confused_read", exclude=[ch], player=ch.name, player_gender=ch.gender)
            return
    ch.tell(*lines)


def _remove(ch: Creature, board: Object, number: int) -> None:
    """Toglie subito il messaggio dalla bacheca; il DB lo cancella un task a parte."""
    boards = store(ch.srv)
    if not boards.messages(_id(board)):
        ch.message(ch.t(f"{P}.errors.empty"))
    elif (msg := boards.pop(_id(board), number)) is None:
        ch.message(ch.t(f"{P}.read.imagination"))
    else:

        spawn(boards.delete_row(ch.srv, msg))
        ch.message(ch.t(f"{P}.remove.done"))
        ch.room.echo(f"{P}.room.removed", exclude=[ch], player=ch.name, number=number)


@command_interceptor
def board_commands(character: Creature, func: CommandWithInfos, args: list[str]) -> bool:
    """Davanti a una bacheca `look board`, `read <n|all>` e `remove <n>` sono suoi (gli altri `look`/`read`/`remove` no)."""
    if func.name not in ("look", "read", "remove") or not args or character.player is None:
        return False
    if (board := board_in_room(character)) is None:
        return False
    word = args[0].lower()
    if func.name == "look":
        if word not in BOARD_WORDS:
            return False
        _show(character, board)
        return True
    if func.name == "read" and (word == "all" or is_uint(word) and int(word) > 0):
        _read(character, board, word)
        return True
    if func.name == "remove" and is_uint(word) and int(word) > 0:
        if max_level(character) < board.proto.min_remove_level:  # type: ignore[attr-defined]
            return False  # `remove` serve anche a togliersi l'equipaggiamento di dosso
        _remove(character, board, int(word))
        return True
    return False
