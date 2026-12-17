import re
from collections.abc import Iterable
from typing import NamedTuple, TypeVar, cast

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.command.exceptions import CommandSyntaxError
from pachimud.mob.mob import Mob
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import ContainerProto
from pachimud.zone.room.room import Exit, RoomExtraDescription
from pachimud.common.helpers.numbers import is_uint
from pachimud.zone.room.room import can_see
from pachimud.character.light import can_see_obj

TargetType = TypeVar("TargetType", bound=Creature | Object | Mob)


def _parse_target(target: str, position: bool, multiple: bool) -> tuple[float, str | None, str]:
    """`3.spada`, `2*spada`, `all.spada` o `spada` -> (numero, `.`/`*`/None, parola); un separatore non ammesso e' un errore di sintassi."""
    if not (found := re.match(r"(\d+|all)(\*|\.)(.+)", target)):
        return 0, None, target
    number, act, keyword = found.groups()
    if (act == "*" and not multiple) or (act == "." and not position):
        raise CommandSyntaxError()
    return (int(number) if number != "all" else float("inf")), act, keyword


def _get_target(
    tlist: list[TargetType],
    target: str,
    position: bool = True,
    multiple: bool = False,
    allow_all: bool = False,
    force_list: bool = False,
) -> TargetType | list[TargetType] | None:
    """Gli elementi di `tlist` con una parola chiave che inizia per quella di `target`: il primo, l'ennesimo (`3.x`) o piu' d'uno (`2*x`, `all.x`)."""
    number, act, keyword = _parse_target(target, position, multiple)
    results = []
    addedd = 0

    def get_keyword(o: TargetType) -> list[str]:
        if isinstance(o, (Mob, Object)):
            return o.keywords.lower().split()
        return [o.name.lower()]

    for idx, o in enumerate(
        [o for o in tlist if any(k.startswith(keyword.lower()) for k in get_keyword(o))], 1
    ):
        if act == "*" and addedd < number and multiple:
            results.append(o)
            addedd += 1
        elif act == "." and number == idx and position:
            return o if not force_list else [o]
        elif number == float("inf") and allow_all:
            results.append(o)
        elif act is None:
            return o if not force_list else [o]
    return results if multiple else None  # senza `multiple` il non trovato e' `None`, non `[]`


def find_item(items: Iterable[Object], word: str) -> Object | None:
    """Il primo oggetto con una parola chiave che inizia per `word` (senza maiuscole)."""
    return next((o for o in items if any(k.startswith(word.lower()) for k in o.keywords.lower().split())), None)


def get_character_target(character: Creature, target: str) -> Creature | None:
    """Restituisce il mob o il giocatore nella stanza che corrisponde a `target`, oppure None se non trovato."""

    return cast(Creature | None, _get_target([c for c in character.room.characters_present if can_see(character, c)], target))


def get_object_extra(character: Creature, target: str) -> RoomExtraDescription | None:
    """Extra description di un oggetto (equipaggiamento, inventario, stanza) con una parola chiave che inizia per `target`."""
    objects = [*character.equipped.values(), *character.inventory, *character.room.objects_present]
    for obj in objects:
        for extra in obj.proto.extra_descriptions:
            if any(k.startswith(target.lower()) for k in extra.keywords.lower().split()):
                return RoomExtraDescription(extra.keywords, extra.text)
    return None


def get_room_extra(character: Creature, target: str) -> RoomExtraDescription | None:
    """Restituisce l'uscita nella stanza che corrisponde a `target`, oppure None se non trovato."""
    for extra in character.room.extra_descriptions:
        if any(k.startswith(target.lower()) for k in extra.keywords.lower().split()):
            return extra
    return None


def _visible_objects(character: Creature) -> list[Object]:
    """Gli oggetti della stanza che `character` vede (al buio solo i `GLOW`)."""

    return [o for o in character.room.objects_present if can_see_obj(character, o)]


def get_object_target(character: Creature, target: str) -> Object | None:
    """Restituisce l'oggetto nella stanza che corrisponde a `target`, oppure None se non trovato."""
    return cast(Object | None, _get_target(_visible_objects(character), target))


def get_carried_target(character: Creature, target: str) -> Object | None:
    """Restituisce l'oggetto che `character` porta con se' e corrisponde a `target`, oppure None."""
    return cast(Object | None, _get_target(character.inventory, target))


class TakeTarget(NamedTuple):
    """Risultato di `get_take_target`: gli oggetti trovati e, se indicato, il contenitore in cui cercarli."""

    items: list[Object]
    container: Object | None = None
    all: bool = False
    """True se la parola digitata inizia per `all`."""
    name: str = ""
    """La parola cercata, quando `items` e' vuoto ma il contenitore e' valido (per dire che non lo contiene)."""


def _get_objects(source: list[Object], target: str) -> list[Object]:
    """Oggetti di `source` per `take`/`drop`: `all` da solo li prende tutti, altrimenti `all.x`, `N*x`..."""
    if target.lower() == "all":
        return list(source)
    return cast(list[Object], _get_target(source, target, multiple=True, allow_all=True, force_list=True))


def _wants_all(target: str) -> bool:
    """True se la parola inizia per `all`."""
    return target.lower().startswith("all")


def _get_container(character: Creature, container: str, closed: str) -> Object | None:
    """Contenitore (inventario, poi stanza) di nome `container`; se manca, e' indossato, chiuso (messaggio `closed`)
    o non e' un contenitore avvisa il giocatore e ritorna None."""
    box = get_carried_target(character, container) or get_object_target(character, container)
    if box is None and (worn := get_equipped_target(character, container)):
        character.message(character.t("common.container_worn", container=worn.short_description))
        return None
    if box is None:
        character.message(character.t("common.no_such_container", container=container))
        return None
    if box.is_container and box.is_closed:
        character.message(character.t(closed, container=box.short_description))
        return None
    if not isinstance(box.proto, ContainerProto):
        character.message(character.t("common.not_container", container=box.short_description))
        return None
    return box


def get_take_target(character: Creature, target: str, container: str = "") -> TakeTarget | None:
    """Oggetti (anche piu' d'uno) che `take`/`drop` trattano e il contenitore facoltativo.

    Con `container` cerca solo nel suo contenuto (il contenitore e' in inventario o nella stanza; se e' indossato
    o chiuso avvisa), altrimenti nella stanza. Se il resolver ha gia' avvisato il giocatore (contenitore assente o non contenitore)
    ritorna `items` vuoto;
    `None` = nessun oggetto trovato (l'injection manda il messaggio generico)."""
    source = _visible_objects(character)
    box = None
    if container:
        if container.lower() == "all":  # `get all all` e `get x all`
            key = "all_from_all" if target.lower() == "all" else "one_container"
            character.message(character.t(f"commands.actions.take.player.{key}"))
            return TakeTarget([])
        if (box := _get_container(character, container.lower(), "commands.actions.take.player.must_open")) is None:
            return TakeTarget([])
        source = box.contents
    found = _get_objects(source, target)
    wants_all = _wants_all(target)  # anche `all` da solo: serve a `take_cmd` per il flag NO_TAKE_ALL
    if found or wants_all:
        return TakeTarget(found, box, wants_all, target)
    return TakeTarget([], box, False, target) if box else None


class DropGold(NamedTuple):
    """`drop <n> monete`: la quantita' d'oro da posare."""

    amount: int


def get_drop_target(character: Creature, target: str, what: str = "") -> TakeTarget | DropGold | None:
    """Oggetti (anche piu' d'uno) che `character` porta in inventario e corrispondono a `target`; `drop <n> monete`
    ritorna `DropGold`. Due parole che non sono quantita' e monete: "Non puoi farlo"."""
    if what:
        if is_uint(target) and what.lower().startswith(("coin", "monet")):
            return DropGold(int(target))
        character.message(character.t("commands.actions.drop.player.cant"))
        return TakeTarget([])
    found = _get_objects(character.inventory, target)
    if found or _wants_all(target):
        return TakeTarget(found, None, _wants_all(target), target)
    return None


def get_put_target(character: Creature, target: str, container: str) -> TakeTarget | None:
    """Oggetti (anche piu' d'uno) dell'inventario che corrispondono a `target` e il contenitore in cui metterli
    (inventario o stanza). Se il contenitore non va bene ha gia' avvisato il giocatore e ritorna `items` vuoto."""
    if (box := _get_container(character, container.lower(), "commands.actions.put.player.closed")) is None:
        return TakeTarget([])
    found = _get_objects(character.inventory, target.lower())
    wants_all = _wants_all(target)
    return TakeTarget(found, box, wants_all, target) if found or wants_all else None


def get_exit_target(character: Creature, target: str) -> Exit | None:
    """Restituisce l'uscita nella stanza che corrisponde a `target`, oppure None se non trovato."""
    target = target.lower()
    if not target:
        return None  # startswith("") varrebbe per tutte le uscite
    exits = sorted(character.room.exits.values(), key=lambda e: e.direction)  # ordine fisso: n, e, s, w, u, d
    # prima il nome esatto (direzione o keyword), poi il prefisso: "e" non deve vincere su una keyword "est"
    for matches in (lambda w: w == target, lambda w: w.startswith(target)):
        for exit in exits:
            if matches(exit.direction.name.lower()) or any(
                matches(k) for k in (exit.keywords or "").lower().split()
            ):
                return exit
    return None


class LookMissing(NamedTuple):
    """`look in`/`look at` senza il bersaglio: `word` e' `in` o `at` (si chiede "in che cosa?" / "a cosa?")."""

    word: str


class LookInside(NamedTuple):
    """`look in <x>`: l'oggetto di cui mostrare il contenuto."""

    box: Object


def get_equipped_target(character: Creature, target: str) -> Object | None:
    """Restituisce l'oggetto indossato/impugnato da `character` che corrisponde a `target`, oppure None."""
    return cast(Object | None, _get_target(list(character.equipped.values()), target))


def get_visible_object_target(character: Creature, target: str) -> Object | None:
    """Oggetto per `look`/`examine`: prima l'equipaggiamento, poi l'inventario, poi la stanza."""
    return (
        get_equipped_target(character, target)
        or get_carried_target(character, target)
        or get_object_target(character, target)
    )


def _get_direction_exit(character: Creature, target: str) -> Exit | None:
    """L'uscita della stanza la cui direzione (north, east...) inizia per `target`, se esiste."""
    if not target:
        return None
    exits = sorted(character.room.exits.values(), key=lambda e: e.direction)
    return next((e for e in exits if e.direction.name.lower().startswith(target.lower())), None)


def get_look_target(
    character: Creature, target: str, extra: str = ""
) -> Creature | Object | Exit | RoomExtraDescription | LookInside | LookMissing | None:
    """Bersaglio di `look`/`examine`.

    `look in <x>` ritorna `LookInside`, `look at <x>` equivale a `look <x>`. Altrimenti: `me`, una creatura della
    stanza, un'extra description (stanza, oggetti), un oggetto (equipaggiamento, inventario, stanza), un'uscita."""
    if target in ("in", "at") and not extra:
        return LookMissing(target)
    if target == "in":
        return LookInside(box) if (box := get_visible_object_target(character, extra)) else None
    if target == "at":
        target, extra = extra, ""
    if target == "me":
        return character
    if door := _get_direction_exit(character, target):  # `look d` guarda giu', non un "dagger"
        return door
    # creatura, poi le extra description (stanza, poi oggetti) che battono l'oggetto per nome
    return (
        get_character_target(character, target)
        or get_room_extra(character, target)
        or get_object_extra(character, target)
        or get_visible_object_target(character, target)
        or get_exit_target(character, target)
    )


def get_param(
    character: "Creature", target_entity: Creature | Object | Exit | RoomExtraDescription | None
) -> dict:
    """Parametri per i messaggi su `target_entity` (`player`, `target`, `short`, `long`, ...)."""
    params = {
        "player": character.name,
        "player_gender": character.gender,
    }
    if target_entity:
        if isinstance(target_entity, Creature):
            if isinstance(target_entity, Mob):
                short, long, detailed = (
                    target_entity.short_description,
                    target_entity.long_description,
                    target_entity.detailed_description,
                )
            elif isinstance(target_entity, Character):
                short, long, detailed = target_entity.name, target_entity.title, target_entity.description
            else:
                short, long, detailed = (
                    character.t("commands.explore.look.other.unknown"),
                    character.t("commands.explore.look.other.unknown"),
                    "",
                )
            params["target"] = target_entity.name
            params["target_gender"] = target_entity.gender
            params["short"] = short
            params["long"] = long
            params["detailed"] = detailed
        elif isinstance(target_entity, Object):
            short, long, action_description = (
                target_entity.short_description,
                target_entity.long_description,
                target_entity.proto.action_description or "",
            )
            params["target"] = short
            params["short"] = short
            params["long"] = long
            params["action_description"] = action_description
        elif isinstance(target_entity, Exit):
            if not target_entity.target_room:
                params["target"] = character.t("commands.explore.look.other.unknown")
                params["short"] = character.t("commands.explore.look.other.unknown")
                params["long"] = character.t("commands.explore.look.other.unknown")
            else:
                params["target"] = target_entity.target_room.name
                params["short"] = target_entity.target_room.name
                # (`look <dir>`): la descrizione dell'uscita, non della stanza di la'; vuota = "nulla di speciale"
                params["long"] = target_entity.description or ""
        elif isinstance(target_entity, RoomExtraDescription):
            params["target"] = target_entity.keywords.split(" ", 1)[0]
            params["short"] = target_entity.text
            params["long"] = target_entity.text
    return params
