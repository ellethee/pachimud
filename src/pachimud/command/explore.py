from logging import getLogger
from random import randint

from pachimud.character.creature import Creature
from pachimud.character.light import can_see_obj
from pachimud.character.look import affect_lines, object_marks
from pachimud.character.classes.abilities import has_ability
from pachimud.character.saving import MAX_MORT, is_immortal, max_level
from pachimud.common.helpers.target import LookInside, LookMissing, get_param
from pachimud.object.object import Object
from pachimud.zone.room.enums import DoorFlag
from pachimud.zone.room.room import Exit

from .args import MaybeThing, Thing, WithPlayer
from .registry import command
from .equipment import show_equipment

log = getLogger(__name__)

GROUP = "explore"
GROUP_DESCRIPTION = "Esplorazione"

_STATUS_THRESHOLDS: tuple[tuple[float, str], ...] = (
    (100, "commands.explore.look.status.excellent"),
    (80, "commands.explore.look.status.few_scratches"),
    (60, "commands.explore.look.status.some_cuts"),
    (40, "commands.explore.look.status.injured"),
    (20, "commands.explore.look.status.bleeding"),
    (0, "commands.explore.look.status.severe_wounds"),
)
_STATUS_DYING = "commands.explore.look.status.dying"


def look_inside(character: Creature, box: Object, intro: str = "") -> None:
    """`look in`: elenca il contenuto di `box` (chiuso e non contenitore hanno un messaggio a parte).
    `intro` e' una riga che precede il messaggio, nello stesso invio."""
    params = get_param(character, box)
    if box.is_drinkcon:  # `look in` su un contenitore di liquidi
        capacity = max(getattr(box.proto, "capacity", 0), 1)
        if box.units <= 0:
            character.message(intro + character.t("commands.explore.look.player.drink_empty", **params))
        else:
            character.message(
                intro
                + character.t(
                    "commands.explore.look.player.drink_full",
                    fullness=character.t(
                        f"commands.explore.look.fullness.{min(box.units * 3 // capacity, 3)}"
                    ),
                    color=character.t(f"commands.explore.look.liquid_color.{box.liquid}"),  # type: ignore[union-attr]
                    **params,
                )
            )
    elif not box.is_container:
        character.message(intro + character.t("commands.explore.look.player.not_container", **params))
    elif box.is_closed:
        character.message(intro + character.t("commands.explore.look.player.container_closed", **params))
    else:
        where = (
            "worn"
            if box in character.equipped.values()
            else "carried"
            if box in character.inventory
            else "here"
        )
        items = "\r\n".join(f"- {o.short_description}{object_marks(character, o)}" for o in box.contents)
        character.message(
            intro
            + character.t(
                "commands.explore.look.player.container_contents",
                where=character.t(f"commands.explore.look.other.{where}"),
                items=items,
                **params,
            )
        )


def _height_description(character: Creature, target: Creature) -> str:
    """Restituisce una stringa con altezza e corporatura del bersaglio, localizzata."""
    match target.height:
        case h if h > 250:
            return character.t("commands.explore.look.heights.extremely_tall", target_gender=target.gender)
        case h if h > 190:
            return character.t("commands.explore.look.heights.very_tall", target_gender=target.gender)
        case h if h > 170:
            return character.t("commands.explore.look.heights.tall", target_gender=target.gender)
        case h if h > 155:
            return character.t("commands.explore.look.heights.average_height", target_gender=target.gender)
        case h if h > 140:
            return character.t("commands.explore.look.heights.short", target_gender=target.gender)
        case _:
            return character.t("commands.explore.look.heights.very_short", target_gender=target.gender)


def _weight_description(character: Creature, target: Creature) -> str:
    """Restituisce una stringa con il peso del bersaglio, localizzata."""
    fRapp = float(target.weight) / (float(target.height) * 0.4536)

    match fRapp:
        case f if f > 3.27:
            return character.t("commands.explore.look.weights.fat", target_gender=target.gender)
        case f if f > 3:
            return character.t("commands.explore.look.weights.large", target_gender=target.gender)
        case f if f > 2.25:
            return character.t("commands.explore.look.weights.sturdy", target_gender=target.gender)
        case f if f > 2:
            return character.t("commands.explore.look.weights.average_build", target_gender=target.gender)
        case f if f > 1.6:
            return character.t("commands.explore.look.weights.thin", target_gender=target.gender)
        case _:
            return character.t("commands.explore.look.weights.frail", target_gender=target.gender)


def _status_description(character: Creature, target: Creature) -> str:
    """Restituisce una stringa con lo stato del bersaglio, localizzata."""
    if target.hit_points_max <= 0:
        return character.t(_STATUS_DYING, target_gender=target.gender)

    percent = 100 * target.hit_points_current / target.hit_points_max
    for threshold, key in _STATUS_THRESHOLDS:
        if percent >= threshold:
            return character.t(key, target_gender=target.gender)
    return character.t(_STATUS_DYING, target_gender=target.gender)


def _peek_inventory(character: Creature, target: Creature) -> None:
    """Guardare in tasca: un ladro vede (a caso, in base al suo livello) cio' che l'altro porta; un immortale vede tutto."""
    if character is target:
        return
    if is_immortal(character):
        seen, header, nothing = list(target.inventory), "inventory", "nothing"
    elif has_ability(character, "thievery"):
        seen = [
            o
            for o in target.inventory
            if can_see_obj(character, o) and randint(0, MAX_MORT) < max_level(character)
        ]
        header, nothing = "pockets", "nothing"
    else:
        return
    character.tell(
        character.t(f"commands.explore.look.peek.{header}"),
        *(
            [f"{o.short_description}{object_marks(character, o)}" for o in seen]
            or [character.t(f"commands.explore.look.peek.{nothing}")]
        ),
    )


def _gmcp_look(character: Creature, target: object) -> None:
    """`Char.Look` per il client grafico italiano: chi o cosa si guarda (mob, giocatore, oggetto)."""
    from pachimud.server.gmcp import italian  # in funzione: rompe un ciclo di import

    if isinstance(target, Creature):
        kind, name = ("mob", getattr(target, "short_description", "") or target.name) if target.is_mob else ("player", target.name)
    elif isinstance(target, Object):
        kind, name = "object", target.short_description
    else:
        return
    italian.emit(character, "Char.Look", italian.look_event(kind, getattr(target, "vnum", 0), name))


def look_at(character: Creature, target: object) -> None:
    """Mostra la descrizione di `target`, o "nulla di speciale" se manca.
    Guardare una creatura avvisa lei e la stanza; `LookInside` mostra il contenuto di un contenitore."""
    if isinstance(target, LookMissing):
        character.message(character.t(f"commands.explore.look.errors.{target.word}_what"))
        return
    if isinstance(target, LookInside):
        look_inside(character, target.box)
        return
    params = get_param(character, target)  # type: ignore[arg-type]
    _gmcp_look(character, target)
    if isinstance(target, Creature):
        params["height"] = _height_description(character, target)
        params["weight"] = _weight_description(character, target)
        params["mounted_on"] = target.mounted_on.name if target.mounted_on else None
        params["ridden_by"] = target.ridden_by.name if target.ridden_by else None
        params["race"] = (
            target.race.name if target.race else character.t("commands.explore.look.other.unknown")
        )
        params["status"] = _status_description(character, target)
        lines = [
            params["detailed"] or character.t("commands.explore.look.player.nothing_special_char", **params),
            character.t("commands.explore.look.target.aspect", **params),
            character.t("commands.explore.look.target.status", **params),
        ]
        if not target.is_mob:  # la razza si dice solo dei giocatori
            lines.insert(2, character.t("commands.explore.look.target.race", **params))
        if target.mounted_on:
            lines.append(character.t("commands.explore.look.target.mounting", **params))
        if target.ridden_by:
            lines.append(character.t("commands.explore.look.target.ridden_by", **params))
        lines.extend(affect_lines(character, target))
        character.tell(*lines)

        show_equipment(character, target, numbered=False)
        _peek_inventory(character, target)
        if target is not character:
            character.qrm(
                to_target=(target, "commands.explore.look.target.looks_at_you"),
                to_room="commands.explore.look.room.looks_at_room",
                params=params,
            )
    elif (
        isinstance(target, Exit) and not params["long"]
    ):  # senza descrizione, il nome della stanza di la'
        character.message(
            target.target_room.name
            if target.target_room
            else character.t("commands.explore.look.player.nothing_special")
        )
    elif isinstance(target, Object) and target.proto.object_type == "NOTE":  # il testo scritto
        if target.text:
            character.tell(character.t("commands.explore.look.player.note_text"), "", target.text)
        else:
            character.message(character.t("commands.explore.look.player.note_empty"))
    else:
        character.message(
            params["long"] or character.t("commands.explore.look.player.nothing_special_obj", **params)
        )
    if (isinstance(target, Exit) and target.target_room and (target.door_flag == DoorFlag.NONE or target.is_open)
            and (character.is_affected("SCRYING") or is_immortal(character))):  # si vede oltre l'uscita
        character.tell(character.t("commands.explore.look.player.scry", direction=character.t(f"directions.{target.direction.name.lower()}")),
                       target.target_room.show(character))


@command("look")
def look(character: WithPlayer, target: MaybeThing = None, *_: str) -> None:
    """Mostra la stanza, oppure una creatura, un oggetto o un'uscita; `look in <contenitore>` ne mostra il contenuto.
    usage: look [at|in] [bersaglio]
    """
    if target is None:
        character.player.show_room()
        from pachimud.server.gmcp import italian  # in funzione: rompe un ciclo di import

        italian.emit(character, "Char.Look", italian.look_event("room", character.room.vnum, character.room.name))
    else:
        look_at(character, target)


@command("read")
def read_cmd(character: WithPlayer, target: MaybeThing = None, *_: str) -> None:
    """Legge qualcosa: e' un `look at`.
    usage: read <cosa>
    """
    if target is None:
        character.message(character.t("commands.explore.look.errors.at_what"))
    else:
        look_at(character, target)


@command("examine")
def examine(character: WithPlayer, target: Thing, *_: str) -> None:
    """Mostra la descrizione dettagliata di un oggetto specifico.
    usage: examine <bersaglio>
    """
    look_at(character, target)
    if isinstance(target, Object) and (
        target.is_container or target.is_drinkcon
    ):  # poi `look in`
        look_inside(character, target, character.t("commands.explore.examine.inside") + "\r\n")
