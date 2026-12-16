"""Editor delle stanze da gioco (`redit`): nome, descrizione, settore, flag, uscite, extra e stanze nuove, scritti nei `rooms*.yaml` della zona
(`zone/editor.py`); a ogni modifica la zona si ricarica (mob e oggetti si rifanno, i giocatori restano dove sono)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import LiteralScalarString

from pachimud.character.creature import Creature
from pachimud.common.helpers.numbers import is_uint
from pachimud.content import flags as flag_catalog
from pachimud.zone import editor
from pachimud.zone.editor import EditError
from pachimud.zone.room.enums import Direction, SectorType

from .registry import command

if TYPE_CHECKING:
    from pachimud.zone.room.room import Room
    from pachimud.zone.zone import Zone

GROUP = "admin"
GROUP_DESCRIPTION = "Amministrazione"
P = f"commands.{GROUP}.redit"
SUBS = ("nome", "name", "desc", "desc+", "settore", "sector", "flag", "uscita", "exit", "scava", "dig", "extra", "crea", "create")


def _direction(word: str) -> Direction:
    """La direzione che `word` abbrevia (nord, n, north, giu'...)."""
    names = {"n": "NORTH", "e": "EAST", "s": "SOUTH", "w": "WEST", "o": "WEST", "u": "UP", "d": "DOWN", "nord": "NORTH", "est": "EAST", "sud": "SOUTH",
             "ovest": "WEST", "su": "UP", "giu": "DOWN"}
    key = word.lower().rstrip("'")
    name = names.get(key) or next((d.name for d in Direction if d.name.startswith(key.upper())), None)
    if name is None:
        raise EditError("bad_direction", word=word)
    return Direction[name]


def _set_exit(room: CommentedMap, direction: Direction, target: int | None) -> None:
    """Imposta (o toglie, con `None`) l'uscita `direction` di una stanza YAML, tenendone porta e parole chiave se c'erano."""
    key = direction.name.lower()
    exits = room.get("exits")
    if target is None:
        if exits is None or key not in exits:
            raise EditError("no_exit", direction=key)
        del exits[key]
        if not exits:
            del room["exits"]
        return
    if exits is None:
        exits = room["exits"] = CommentedMap()
    if key in exits:
        exits[key]["target_vnum"] = target
    else:
        exits[key] = CommentedMap({"target_vnum": target})


def _extra(room: CommentedMap, rest: str) -> None:
    """`extra <parole> = <testo>` aggiunge o cambia una descrizione extra; `extra <parole> -` la toglie."""
    if rest.rstrip().endswith(" -") or rest.strip() == "-":
        keywords, text = rest.rsplit("-", 1)[0].strip(), None
    elif "=" in rest:
        keywords, text = (part.strip() for part in rest.split("=", 1))
    else:
        raise EditError("usage")
    extras = room.get("extra_descriptions")
    if text is None:
        kept = [e for e in extras or [] if e["keywords"] != keywords]
        if len(kept) == len(extras or []):
            raise EditError("no_extra", keywords=keywords)
        if kept:
            room["extra_descriptions"] = CommentedSeq(kept)
        else:
            del room["extra_descriptions"]
        return
    if extras is None:
        extras = room["extra_descriptions"] = CommentedSeq()
    for e in extras:
        if e["keywords"] == keywords:
            e["text"] = text
            return
    extras.append(CommentedMap({"keywords": keywords, "text": text}))


def _apply(here: Room, sub: str, rest: str) -> list[Zone]:
    """Esegue una modifica alla stanza `here`; ritorna le zone da ricaricare."""
    zone: Zone = here.zone  # type: ignore[assignment]
    vnum = here.vnum
    if sub in ("nome", "name"):
        editor.edit_room(zone, vnum, lambda r: r.__setitem__("name", rest))
    elif sub in ("desc", "desc+"):
        def describe(r: CommentedMap) -> None:
            """Imposta la descrizione della stanza; con `desc+` aggiunge `rest` a quella esistente."""
            text = f"{r.get('description', '')}\n\n{rest}" if sub == "desc+" else rest
            r["description"] = LiteralScalarString(text.replace("\\n", "\n"))
        editor.edit_room(zone, vnum, describe)
    elif sub in ("settore", "sector"):
        if rest.upper() not in SectorType.__members__:
            raise EditError("bad_sector", sector=rest, choices=", ".join(SectorType.__members__))
        editor.edit_room(zone, vnum, lambda r: r.__setitem__("sector_type", rest.upper()))
    elif sub == "flag":
        info = flag_catalog.lookup("room", rest)
        if info is None:
            raise EditError("bad_flag", flag=rest)

        def toggle(r: CommentedMap) -> None:
            """Aggiunge o toglie il flag alla stanza; se non restano flag cancella la voce `flags`."""
            flags = [f for f in r.get("flags") or []]
            if any(flag_catalog.normalize(f) == info.name for f in flags):
                flags = [f for f in flags if flag_catalog.normalize(f) != info.name]
            else:
                flags.append(info.name)
            if flags:
                r["flags"] = CommentedSeq(flags)
            else:
                r.pop("flags", None)
        editor.edit_room(zone, vnum, toggle)
    elif sub in ("uscita", "exit"):
        words = rest.split()
        if len(words) != 2:
            raise EditError("usage")
        direction = _direction(words[0])
        target = None if words[1] == "-" else int(words[1])
        editor.edit_room(zone, vnum, lambda r: _set_exit(r, direction, target))
    elif sub == "extra":
        editor.edit_room(zone, vnum, lambda r: _extra(r, rest))
    return [zone]


def _dig(here: Room, rest: str) -> list[Zone]:
    """`scava <dir> [vnum]`: collega con uscite di andata e ritorno la stanza `vnum` (nuova se non esiste, o la prima libera della zona)."""
    words = rest.split()
    if not words or len(words) > 2 or (len(words) == 2 and not is_uint(words[1])):
        raise EditError("usage")
    direction = _direction(words[0])
    zone: Zone = here.zone  # type: ignore[assignment]
    target = int(words[1]) if len(words) == 2 else editor.free_vnum(zone)
    there = here.manager.rooms.get(target) if here.manager else None
    back = direction.opposite.name.lower()
    zones = [zone]
    if there is None:
        editor.create_room(zone, target, f"Stanza {target}", {back: here.vnum})
    else:
        zones.append(there.zone)  # type: ignore[arg-type]
        editor.edit_room(there.zone, target, lambda r: _set_exit(r, direction.opposite, here.vnum))  # type: ignore[arg-type]
    editor.edit_room(zone, here.vnum, lambda r: _set_exit(r, direction, target))
    return zones


def _create(here: Room, rest: str) -> list[Zone]:
    """`crea <vnum> <nome>`: una stanza nuova nella zona, senza uscite."""
    vnum, _, name = rest.partition(" ")
    if not is_uint(vnum) or not name.strip():
        raise EditError("usage")
    editor.create_room(here.zone, int(vnum), name.strip())  # type: ignore[arg-type]
    return [here.zone]  # type: ignore[list-item]


@command("redit", aliases=("edstanza",))
def redit(character: Creature, *words: str) -> None:
    """Modifica la stanza in cui sei, scrivendo nel YAML della zona (poi la zona si ricarica).
    usage: redit nome|desc|desc+|settore|flag|uscita|scava|extra|crea ...
    """
    t = character.t
    if not words or words[0].lower() not in SUBS or character.room.zone is None:
        character.message(t(f"{P}.usage"))
        return
    sub, rest = words[0].lower(), " ".join(words[1:]).strip()
    if sub != "scava" and sub != "dig" and sub not in ("crea", "create") and not rest and sub != "flag":
        character.message(t(f"{P}.usage"))
        return
    here = character.room
    try:
        if sub in ("scava", "dig"):
            zones = _dig(here, rest)
        elif sub in ("crea", "create"):
            zones = _create(here, rest)
        else:
            zones = _apply(here, sub, rest)
        for zone in zones:
            here.manager.reload_zone(zone)  # type: ignore[union-attr]
    except EditError as exc:
        character.message(t(f"{P}.errors.{exc.key}", **exc.params))
        return
    except ValueError:
        character.message(t(f"{P}.usage"))
        return
    character.message(t(f"{P}.done", sub=sub))
