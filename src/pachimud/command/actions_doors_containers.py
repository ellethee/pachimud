"""Porte e contenitori: `open`, `close`, `lock`, `unlock`.

Il bersaglio e' un contenitore (portato o nella stanza) oppure un'uscita con una porta, trovata per direzione o
keyword. Aprire, chiudere e (s)bloccare una porta cambia anche il lato opposto."""

from logging import getLogger
from random import randint

from pachimud.character.classes.abilities import has_ability
from pachimud.character.creature import Creature
from pachimud.fight.combat import learn_from_mistake, set_wait, violence_pulses
from pachimud.common.helpers.target import get_carried_target, get_exit_target, get_object_target, get_param
from pachimud.object.enums import ObjectWearPosition
from pachimud.object.object import Object
from pachimud.zone.room.enums import Direction, DoorFlag
from pachimud.zone.room.room import Exit

from .args import _TARGET
from .fight_skills import _learned

from .registry import command
from pachimud.trigger import engine

log = getLogger(__name__)

GROUP = "actions"
GROUP_DESCRIPTION = "Azioni"


def get_door_target(character: Creature, target: str) -> Object | Exit | None:
    """Oggetto portato, oggetto nella stanza o uscita che corrisponde a `target`; `None` se non trova nulla."""
    return (
        get_carried_target(character, target)
        or get_object_target(character, target)
        or get_exit_target(character, target)
    )


def _keyword_matches(door: Exit, word: str) -> bool:
    """`word` indica la porta `door`: una sua keyword (anche iniziale), o niente keyword se non e' segreta ("secret" la rivela)."""
    if door.keywords:
        return any(k.startswith(word) for k in door.keywords.lower().split())
    return not door.is_secret or word == "secret"


def find_door_target(
    character: Creature, prefix: str, word: str | None, direction: str | None
) -> Object | Exit | None:
    """Bersaglio di `open <cosa> [direzione]`: con la direzione, la porta li' che risponde a `word`.

    Manda l'errore al personaggio e ritorna `None` se non trova nulla."""
    if not word:
        character.message(character.t(f"{prefix}.help.usage"))
        return None
    word = word.lower()
    if direction is None:
        if (found := get_door_target(character, word)) is None:
            character.message(character.t(_TARGET[0], name=word))
        return found
    wanted = direction.lower()
    found_dir = next(
        (
            d
            for d in Direction
            if any(
                n.startswith(wanted)
                for n in (d.name.lower(), character.t(f"directions.{d.name.lower()}").lower())
            )
        ),
        None,
    )
    if found_dir is None:
        character.message(character.t(f"commands.{GROUP}.door.errors.not_direction", name=direction))
        return None
    door = character.room.exits.get(found_dir)
    if door is None or door.door_flag == DoorFlag.NONE or not _keyword_matches(door, word):
        character.message(
            character.t(
                f"commands.{GROUP}.door.errors.not_there",
                name=word,
                direction=character.t(f"directions.{found_dir.name.lower()}"),
            )
        )
        return None
    return door


def has_key(character: Creature, key_vnum: int) -> bool:
    """La chiave `key_vnum` e' nell'inventario o tenuta in mano (`HOLD`), non indossata altrove."""
    return any(o.vnum == key_vnum for o in (*character.inventory, character.equipped.get(ObjectWearPosition.HOLD)) if o is not None)


def _variant(exit_: Exit) -> str:
    """Suffisso delle chiavi dei messaggi di una porta: segreta, con genere (se ha un nome) o senza keyword."""
    if exit_.is_secret:
        return "secret"
    if exit_.door_name is None:
        return "plain"
    return "male" if exit_.is_male else "female"


def _tell(character: Creature, prefix: str, key: str, target: Object | Exit, **extra: str) -> None:
    """Messaggio `<prefix>.errors.<key>` per un errore, scegliendo la variante col genere per le porte."""
    suffix = (
        f"_{'male' if target.is_male else 'female'}"
        if isinstance(target, Exit) and key.endswith("_g")
        else ""
    )
    character.message(character.t(f"{prefix}.errors.{key.removesuffix('_g')}{suffix}", **extra))


def _announce(character: Creature, prefix: str, target: Object | Exit) -> None:
    """Conferma a chi agisce e avviso agli altri nella stanza."""
    params = get_param(character, target)
    if isinstance(target, Object):
        character.qrm(to_me=f"{prefix}.player.done", to_room=f"{prefix}.room.object", params=params)
        return
    params.update(door=target.door_name or "", direction=target.direction.name.lower())
    character.qrm(
        to_me=f"{prefix}.player.done", to_room=f"{prefix}.room.door_{_variant(target)}", params=params
    )


def _announce_other_side(prefix: str, door: Exit, back: Exit) -> None:
    """Avviso a chi sta dall'altra parte della porta (se la stanza esiste e ha l'uscita di ritorno)."""
    if door.target_room is not None:
        door.target_room.echo(
            f"{prefix}.other.{_variant(back)}",
            door=back.door_name or "",
            direction=back.direction.name.lower(),
        )


def do_open(character: Creature, target: Object | Exit) -> None:
    """Apre una porta o un contenitore."""
    p = f"commands.{GROUP}.open"
    if isinstance(target, Object):
        if not target.is_container:
            _tell(character, p, "not_container", target)
        elif not target.is_closed:
            _tell(character, p, "already_open", target)
        elif not target.is_closable:
            _tell(character, p, "not_closable", target)
        elif target.is_locked:
            _tell(character, p, "locked", target)
        else:
            target.state["closed"] = False
            _announce(character, p, target)
        return
    if target.door_flag.name == "NONE":
        _tell(character, p, "not_door", target)
    elif not target.is_closed:
        _tell(character, p, "already_open_g", target)
    elif target.is_locked:
        _tell(character, p, "locked_door_g", target)
    elif target.open_cmd:  # si apre solo con il suo comando (`pull`, `dig`...)
        _tell(character, p, "other_cmd_g", target)
    else:
        target.is_open = True
        _announce(character, p, target)
        if back := target.back:
            back.is_open = True
            _announce_other_side(p, target, back)


def do_close(character: Creature, target: Object | Exit) -> None:
    """Chiude una porta o un contenitore."""
    p = f"commands.{GROUP}.close"
    if isinstance(target, Object):
        if not target.is_container:
            _tell(character, p, "not_container", target)
        elif target.is_closed:
            _tell(character, p, "already_closed", target)
        elif not target.is_closable:
            _tell(character, p, "not_closable", target)
        else:
            target.state["closed"] = True
            _announce(character, p, target)
        return
    if target.door_flag.name == "NONE":
        _tell(character, p, "not_door", target)
    elif target.is_closed:
        _tell(character, p, "already_closed_g", target)
    elif target.open_cmd:
        _tell(character, p, "other_cmd_g", target)
    else:
        target.is_open = False
        _announce(character, p, target)
        if back := target.back:
            back.is_open = False
            if not back.is_secret:  # un passaggio segreto non annuncia la chiusura
                _announce_other_side(p, target, back)


def _key_checks(character: Creature, p: str, target: Object | Exit) -> bool:
    """Controlli comuni a `lock` e `unlock`: serratura e chiave. Ritorna `True` se si puo' procedere."""
    if target.key_vnum is None:
        _tell(character, p, "no_lock", target)
    elif not has_key(character, target.key_vnum):
        _tell(character, p, "no_key", target)
    else:
        return True
    return False


def do_lock(character: Creature, target: Object | Exit) -> None:
    """Chiude a chiave una porta o un contenitore."""
    p = f"commands.{GROUP}.lock"
    if isinstance(target, Object):
        if not target.is_container:
            _tell(character, p, "not_container", target)
        elif not target.is_closed:
            _tell(character, p, "close_first", target)
        elif _key_checks(character, p, target):
            if target.is_locked:
                _tell(character, p, "already_locked", target)
            else:
                target.state["locked"] = True
                _announce(character, p, target)
        return
    if target.door_flag.name == "NONE":
        _tell(character, p, "not_door", target)
    elif not target.is_closed:
        _tell(character, p, "close_first", target)
    elif _key_checks(character, p, target):
        if target.is_locked:
            _tell(character, p, "already_locked", target)
        else:
            target.is_locked = True
            if back := target.back:
                back.is_locked = True
            _announce(character, p, target)


def do_unlock(character: Creature, target: Object | Exit) -> None:
    """Apre la serratura di una porta o di un contenitore con la chiave."""
    p = f"commands.{GROUP}.unlock"
    if isinstance(target, Object):
        if not target.is_container:
            _tell(character, p, "not_container", target)
        elif _key_checks(character, p, target):
            if not target.is_locked:
                _tell(character, p, "not_locked", target)
            else:
                target.state["locked"] = False
                _announce(character, p, target)
        return
    if target.door_flag.name == "NONE":
        _tell(character, p, "not_door", target)
    elif not target.is_closed:
        _tell(character, p, "not_closed", target)
    elif _key_checks(character, p, target):
        if not target.is_locked:
            _tell(character, p, "not_locked", target)
        else:
            target.is_locked = False
            if back := target.back:
                back.is_locked = False
            _announce(character, p, target)


def do_pick(character: Creature, target: Object | Exit) -> None:
    """Scassa la serratura di una porta o di un contenitore senza chiave (ordine dei controlli)."""
    p = f"commands.{GROUP}.pick"
    if isinstance(target, Object):
        if not target.is_container:
            _tell(character, p, "not_container", target)
        elif not target.is_closed:
            _tell(character, p, "not_closed", target)
        elif target.key_vnum is None:
            _tell(character, p, "no_lock", target)
        elif not target.is_locked:
            _tell(character, p, "not_locked", target)
        elif target.is_pickproof:
            _tell(character, p, "pickproof", target)
        else:
            target.state["locked"] = False
            _announce(character, p, target)
        return
    if target.door_flag == DoorFlag.NONE:
        _tell(character, p, "not_door", target)
    elif not target.is_closed:
        _tell(character, p, "not_closed", target)
    elif target.key_vnum is None:
        _tell(character, p, "no_lock", target)
    elif not target.is_locked:
        _tell(character, p, "not_locked", target)
    elif target.door_flag == DoorFlag.PICKPROOF:
        _tell(character, p, "pickproof", target)
    else:
        target.is_locked = False
        if back := target.back:
            back.is_locked = False
        _announce(character, p, target)


def _run(action, name: str, character: Creature, word: str | None, direction: str | None) -> None:
    """Trova il bersaglio (con la direzione se c'e') ed esegue `action`."""
    if (target := find_door_target(character, f"commands.{GROUP}.{name}", word, direction)) is not None:
        action(character, target)


@command("open")
def open_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Apre una porta o un contenitore.
    usage: open <porta o contenitore> [direzione]
    """
    if word and character.room is not None:

        if engine.fire_block(character.room, "open", character, f"{word} {direction or ''}".strip(), room=character.room):  # trigger `open` della stanza
            return
    _run(do_open, "open", character, word, direction)


@command("close")
def close_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Chiude una porta o un contenitore.
    usage: close <porta o contenitore> [direzione]
    """
    _run(do_close, "close", character, word, direction)


@command("lock")
def lock_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Chiude a chiave una porta o un contenitore.
    usage: lock <porta o contenitore> [direzione]
    """
    _run(do_lock, "lock", character, word, direction)


@command("unlock")
def unlock_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Apre la serratura di una porta o di un contenitore con la chiave.
    usage: unlock <porta o contenitore> [direzione]
    """
    _run(do_unlock, "unlock", character, word, direction)


@command("pick")
def pick_cmd(character: Creature, word: str | None = None, direction: str | None = None, *_: str) -> None:
    """Scassa la serratura di una porta o di un contenitore senza chiave.
    usage: pick <porta o contenitore> [direzione]
    """
    ch = character
    if not has_ability(ch, "pick_lock"):  # prima di guardare il bersaglio
        ch.message(ch.t(f"commands.{GROUP}.pick.errors.not_thief"))
    elif randint(1, 101) > min(100, _learned(ch, "pick_lock")):
        ch.message(ch.t(f"commands.{GROUP}.pick.errors.failed"))
        learn_from_mistake(ch, "pick_lock", 90)
        set_wait(ch, violence_pulses(ch) * 4)
    else:
        _run(do_pick, "pick", ch, word, direction)
