"""Comandi per i giocatori: who, whozone, where, title, save, alias (e `0`-`9`), prompt."""

from typing import Any, cast

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.prompt import PRESETS
from pachimud.character.saving import MAX_MORT, is_immortal, max_level
from pachimud.object.object import Object
from pachimud.zone.room.flag_helpers import room_has_flag
from pachimud.zone.room.room import can_see, seen_as

from .registry import async_command, command
from pachimud.common.helpers.numbers import is_uint
from pachimud.character.light import can_see_obj
from pachimud.fight.combat import everyone
from pachimud.character.models import PlayerCharacter
from pachimud.character.prompt import mask_for
import sqlalchemy as sa

GROUP = "players"
GROUP_DESCRIPTION = "Giocatori"

TITLE_MAX = 150
"""Lunghezza massima del titolo (oltre i 200 si taglia a 150)."""
SAINT = 53
"""Livello minimo per cercare gli oggetti con `where`."""
ALIAS_MAX = 80
"""Lunghezza massima di un alias."""
WHO_COLUMN = 26
"""Larghezza della colonna di livello e classi in `who`."""


def _class_abbreviations(ch: Character) -> str:
    """Le classi di `ch` come in `who` (`W`, `T/M`...)."""
    return "/".join((ch.class_defs[cid].abbreviation or ch.class_defs[cid].name) if cid in ch.class_defs else cid for cid in ch.levels)


def _rank(ch: Character) -> str:
    """`Newbie`..`Adept` dalla media dei livelli, o il grado dell'immortale (`rank.<livello>`)."""
    level = max_level(ch)
    if level > MAX_MORT:
        return ch.t(f"commands.players.who.rank.r{level}") if level <= MAX_MORT + 10 else ch.t(f"commands.players.who.rank.r{MAX_MORT + 10}")
    avg = sum(ch.levels.values()) // max(1, len(ch.levels))
    kind = "newbie" if avg < 11 else "chump" if avg < 21 else "medium" if avg < 31 else "expert" if avg < 41 else "adept"
    return ch.t(f"commands.players.who.rank.{kind}")


def is_legend(person: Any) -> bool:
    """Una Leggenda in questo momento (`quest/state.py`); falso per chi non ha un registro di quest (un personaggio senza server)."""
    from pachimud.quest.state import is_legend as legend  # in funzione: rompe un ciclo di import

    try:
        return legend(person)
    except (AttributeError, TypeError):
        return False


def _who_lines(viewer: Creature, zone_only: bool, name_mask: str, gods_only: bool) -> list[str]:
    """Una riga per ogni giocatore collegato che passa i filtri."""
    lines: list[str] = []
    pcs = list(getattr(viewer.srv, "pcs", {}).values())
    for player in pcs:
        person = getattr(player, "character", None)
        if person is None or person.room.is_void:
            continue
        if name_mask and not person.name.lower().startswith(name_mask.lower()):
            continue
        if gods_only and not is_immortal(person):
            continue
        if zone_only and getattr(person.room, "zone", None) is not getattr(viewer.room, "zone", None):
            continue
        if zone_only:
            if person.hidden and not is_immortal(viewer):
                continue
            line = viewer.t("commands.players.who.zone_line", name=person.name, room=person.room.name)
            if is_immortal(viewer):
                line += f" [{person.room.vnum}]"
        else:
            label = f"{_rank(person)} {_class_abbreviations(person)}".strip() if not is_immortal(person) else _rank(person)
            if getattr(person, "clan_captain", False):  # il Capoclan al posto della categoria
                label = viewer.t("commands.players.who.clan_captain")
            line = viewer.t("commands.players.who.line", label=label.center(WHO_COLUMN), name=person.name,
                            title=getattr(person, "clan_title", "") or person.title)
        if not zone_only and is_legend(person):
            line += viewer.t("commands.players.who.legend")
        if person.afk:
            line += viewer.t("commands.players.who.afk")
        if "racewar" in person.preferences:
            line += viewer.t("commands.players.who.pkill")
        lines.append(line)
    return lines


def _who(character: Creature, words: tuple[str, ...], zone_only: bool) -> None:
    """Elenco dei giocatori; `-g` solo gli dei, una parola filtra per nome."""
    flags = "".join(w[1:] for w in words if w.startswith("-") and len(w) > 1)
    mask = next((w for w in words if not w.startswith("-")), "")
    lines = _who_lines(character, zone_only, mask, "g" in flags)
    kind = "zone" if zone_only else "all"
    character.tell(
        character.t(f"commands.players.who.header.{kind}", server=getattr(getattr(character.srv, "cfg", None), "server_name", "")),
        *lines,
        "",
        character.t("commands.players.who.total_gods" if "g" in flags else "commands.players.who.total", count=len(lines)),
    )


@command("who")
def who(character: Creature, *words: str) -> None:
    """Elenco dei giocatori collegati (`-g` solo gli dei, una parola per cercare un nome).
    usage: who [-g] [nome]
    """
    _who(character, words, zone_only=False)


@command("whozone")
def whozone(character: Creature, *words: str) -> None:
    """Elenco dei giocatori collegati nella tua zona.
    usage: whozone [nome]
    """
    _who(character, words, zone_only=True)


def _matches(creature: Creature, name: str) -> bool:
    """`isname`: ogni parola di `name` e' l'inizio di una delle parole chiave della creatura."""
    keywords = (getattr(creature, "keywords", "") or creature.name).lower().split()
    return all(any(k.startswith(w) for k in keywords) for w in name.lower().split())


@command("where")
def where(character: Creature, *words: str) -> None:
    """Dove si trova qualcuno (in zona; gli immortali ovunque; senza nome i soli immortali vedono i giocatori).
    usage: where [nome]
    """
    immortal = is_immortal(character)
    srv = cast(Any, character.srv)
    if not words:
        if not immortal:
            character.message(character.t("commands.players.where.what"))
            return
        lines = [character.t("commands.players.where.header"), "-" * 10]
        for player in list(srv.pcs.values()):
            person = getattr(player, "character", None)
            if person is not None and not person.room.is_void and can_see(character, person):
                lines.append(f"{person.name:<20} - {person.room.name} [{person.room.vnum}]")
        character.tell(*lines)
        return
    if not immortal and room_has_flag(character.room, "NO_WHERE"):  # `NODOVE`
        character.message(character.t("commands.players.where.no_where"))
        return
    name = " ".join(words)
    pcs = [p.character for p in srv.pcs.values() if getattr(p, "character", None) is not None]
    candidates = [*pcs, *srv.mobs.values()]
    found = [
        c for c in candidates
        if _matches(c, name) and not c.room.is_void and can_see(character, c)
        and (immortal or not room_has_flag(c.room, "NO_POSITION"))  # `NOPOSIZIONE`
        and (immortal or getattr(c.room, "zone", None) is getattr(character.room, "zone", None))
    ]
    if not immortal:
        found = found[:1]
    lines = []
    for index, creature in enumerate(found, 1):
        line = f"{seen_as(character, creature):<40}- {creature.room.name} "
        if immortal:
            line += f"[{creature.room.vnum}]"
        lines.append((f"[{index:2}] " if len(found) > 1 or immortal else "") + line)
    if max_level(character) >= SAINT:
        lines += _where_objects(character, name, len(found))
    if not lines:
        character.message(character.t("commands.players.where.none"))
        return
    character.tell(*lines)


def _where_objects(ch: Creature, name: str, count: int) -> list[str]:
    """`where <oggetto>` (dai santi in su): ogni oggetto con quella parola chiave e dove si trova (a terra, portato,
    indossato o dentro un altro oggetto); `count` e' quanti risultati ci sono gia' per numerare i nuovi."""

    t = ch.t
    words = name.lower().split()
    lines: list[str] = []

    def add(obj: Object, where: str) -> None:
        """Aggiunge la riga di `obj` se corrisponde al nome e si vede, poi scende nel suo contenuto."""
        keywords = obj.keywords.lower().split()
        if all(any(k.startswith(w) for k in keywords) for w in words) and can_see_obj(ch, obj):
            lines.append(f"[{count + len(lines) + 1:2}] {obj.short_description:<40}- {where}")
        for inner in obj.contents:
            add(inner, t("commands.players.where.in_object", object=obj.short_description))

    for owner in everyone(ch.srv):
        for item in owner.inventory:
            add(item, t("commands.players.where.carried", who=seen_as(ch, owner)))
        for item in owner.equipped.values():
            add(item, t("commands.players.where.worn", who=seen_as(ch, owner)))
    for room in cast(Any, ch.srv).rooms.values():
        for item in room.objects_present:
            add(item, f"{room.name} [{room.vnum}]")
    return lines


@command("title")
def title(character: Character, *words: str) -> None:
    """Cambia il titolo mostrato dopo il tuo nome.
    usage: title <titolo>
    """
    text = " ".join(words).strip()
    if not text:
        return
    if len(text) > 200:
        character.message(character.t("commands.players.title.too_long"))
        return
    text = text[:TITLE_MAX]
    character.title = text
    character.message(character.t("commands.players.title.done", title=text))


@async_command("save")
async def save(character: Character, *_: str) -> None:
    """Salva il personaggio."""
    if not isinstance(character, Character):
        return
    await character.save_instance()
    character.message(character.t("commands.players.save.done"))


@async_command("whois")
async def whois(character: Creature, name: str | None = None, *_: str) -> None:
    """Se esiste un giocatore con quel nome (l'email non si da' mai: non e' nel modello).
    usage: whois <nome>
    """

    if not name:
        character.message(character.t("commands.players.whois.usage"))
        return
    async with character.srv.get_session() as session:  # type: ignore[union-attr]
        found = (await session.execute(sa.select(PlayerCharacter.name).where(sa.func.lower(PlayerCharacter.name) == name.lower()))).scalar()
    if found is None:
        character.message(character.t("commands.players.whois.not_found"))
    else:
        character.message(character.t("commands.players.whois.private", name=found))


@command("alias")
def alias(character: Character, *words: str) -> None:
    """Senza argomenti elenca i tuoi alias; `alias <0-9> <comando>` ne definisce uno (si usa scrivendo il numero).
    usage: alias [numero comando]
    """
    if not words:
        if not character.aliases:
            character.message(character.t("commands.players.alias.none"))
            return
        character.tell(*(f"[{n}] {character.aliases[n]}" for n in sorted(character.aliases)))
        return
    number = words[0]
    if not is_uint(number) or int(number) > 9 or len(number) != 1:
        character.message(character.t("commands.players.alias.digits"))
        return
    character.aliases.pop(number, None)
    line = " ".join(words[1:])
    first = line.split(maxsplit=1)[0] if line else ""
    if not line:
        character.message(character.t("commands.players.alias.need_command"))
    elif is_uint(first[0]):
        character.message(character.t("commands.players.alias.nested"))
    elif "alias".startswith(first.lower()):
        character.message(character.t("commands.players.alias.itself"))
    elif len(line) > ALIAS_MAX:
        character.message(character.t("commands.players.alias.long"))
    else:
        character.aliases[number] = line
        character.aliases = dict(character.aliases)  # riassegnato: il dirty tracking non vede le mutazioni


def expand_alias(character: Creature, line: str) -> str:
    """Se `line` comincia con un numero da `0` a `9` che e' un tuo alias, diventa il comando salvato
    seguito dalle parole scritte dopo il numero."""
    head, _, rest = line.strip().partition(" ")
    command_line = getattr(character, "aliases", {}).get(head) if len(head) == 1 and is_uint(head) else None
    return f"{command_line} {rest}".strip() if command_line else line


@command("prompt")
def prompt(character: Character, *words: str) -> None:
    """Imposta il prompt (`prompt <n>` uno predefinito, `prompt <maschera>` con `%h` punti ferita, `%m` mana, `%v` movimento...).
    usage: prompt [numero | maschera]
    """

    text = " ".join(words).strip()
    if not text:
        character.message(character.t("commands.players.prompt.current", prompt=mask_for(character)))
    elif is_uint(text):
        number = int(text)
        if number > 39 and not is_immortal(character):
            character.message(character.t("commands.players.prompt.eh"))
        elif number not in PRESETS:
            character.message(character.t("commands.players.prompt.invalid"))
        else:
            character.prompt = PRESETS[number]
    else:
        character.prompt = text
