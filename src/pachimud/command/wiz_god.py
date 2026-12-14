"""Comandi avanzati degli immortali: advance, snoop, unsnoop, switch (con `return` in
`shapes.py`), string, show, silence, wizlock. Ognuno ha il livello minimo e lascia una riga nel log con chi l'ha usato e
su chi: mai password ne' dati di login."""

from __future__ import annotations

from logging import getLogger
from typing import Any, cast

from pachimud.character.character import Character
from pachimud.character.classes.abilities import defined_classes
from pachimud.character.control import take_control
from pachimud.character.creature import Creature
from pachimud.character.leveling import advance_level, exp_for, set_title
from pachimud.character.saving import max_level
from pachimud.mob.mob import Mob
from pachimud.object.object import Object
from pachimud.zone.room.room import can_see

from .registry import async_command, command
from .wiz import CREATOR, DEMIGOD, IMPLEMENTOR, SAINT, _find_char, _keywords
from pachimud.common.helpers.numbers import is_uint

log = getLogger(__name__)

GROUP = "wiz"
GROUP_DESCRIPTION = "Immortali"
P = f"commands.{GROUP}"

GOD = 56
"""Livello di `snoop`."""
MAX_SHOW_LINES = 200
"""Righe di `show` oltre le quali l'elenco si tronca (senza impaginazione)."""


def _class_letters(ch: Creature) -> dict[str, str]:
    """`{lettera: id classe}` di `advance`, dal campo `letters` delle classi."""
    classes = sorted(defined_classes(ch).items(), key=lambda c: (c[1].index is None, c[1].index or 0), reverse=True)
    return {letter: cid for cid, cls in classes for letter in cls.letters.lower()}


def _srv(ch: Creature) -> Any:
    return cast(Any, ch.srv)


def _here(ch: Creature, word: str) -> Creature | None:
    """Una creatura nella stanza di `ch` (anche lui) che `ch` vede, per parola chiave."""
    return next((c for c in ch.room.characters_present if can_see(ch, c) and any(k.startswith(word.lower()) for k in _keywords(c))), None)


# --- advance -----------------------------------------------------------------------------------------------------------


@command("advance")
def advance(character: Creature, *words: str) -> None:
    """Porta un giocatore a un livello dato in una classe (solo avanti: l'esperienza sale al livello e il personaggio sale).
    usage: advance <nome> <classe: M C W T D K B S P R I> <livello>
    """
    ch = character
    if not words:
        ch.message(ch.t(f"{P}.advance.who"))
        return
    victim = _here(ch, words[0])
    letters = _class_letters(ch)
    if victim is None:
        ch.message(ch.t(f"{P}.advance.nobody"))
    elif not isinstance(victim, Character):
        ch.message(ch.t(f"{P}.advance.npc"))
    elif len(words) < 2 or words[1][:1].lower() not in letters:
        ch.message(ch.t(f"{P}.advance.class"))
    elif (cid := letters[words[1][:1].lower()]) not in victim.levels:
        ch.message(ch.t(f"{P}.advance.not_class"))
    elif len(words) < 3 or not is_uint(words[2]):
        ch.message(ch.t(f"{P}.advance.level"))
    else:
        new, old = int(words[2]), victim.levels[cid]
        if new < old:
            ch.message(ch.t(f"{P}.advance.lower"))
        elif new > IMPLEMENTOR:
            ch.message(ch.t(f"{P}.advance.top"))
        elif new == old:
            ch.message(ch.t(f"{P}.advance.same"))
        else:
            victim.message(victim.t(f"{P}.advance.victim"))
            for level in range(old + 1, new + 1):
                if (needed := exp_for(victim, cid, level)) is not None:
                    victim.experience = max(victim.experience, needed)
                advance_level(victim, cid)
            set_title(victim)
            log.info("%s porta %s a %s livello %d (era %d)", ch.name, victim.name, cid, new, old)
            ch.message(ch.t(f"{P}.advance.done"))


# --- snoop -------------------------------------------------------------------------------------------------------------


@command("snoop")
def snoop(character: Creature, *words: str) -> None:
    """Vedi quello che un altro giocatore riceve e scrive (col `% ` davanti); `snoop` su di te o `unsnoop` smette.
    usage: snoop <nome>
    """
    ch = character
    player = ch.player
    if player is None or not isinstance(ch, Character):
        return
    victim = _find_char(ch, words[0]) if words else None
    if not words:
        ch.message(ch.t(f"{P}.snoop.who"))
    elif not isinstance(victim, Character):
        ch.message(ch.t(f"{P}.snoop.nobody"))
    elif victim is ch:
        _stop_snooping(ch)
        ch.message(ch.t(f"{P}.snoop.self"))
    elif victim.player is None:
        ch.message(ch.t(f"{P}.snoop.nolink"))  # link dead: niente connessione da spiare
    elif victim.player.snoop_by is not None:
        ch.message(ch.t(f"{P}.snoop.busy"))
    elif max_level(victim) >= max_level(ch):
        ch.message(ch.t(f"{P}.snoop.failed"))
    else:
        _stop_snooping(ch)
        player.snooping, victim.player.snoop_by = victim.player, player
        log.info("%s spia %s", ch.name, victim.name)
        ch.message(ch.t(f"{P}.snoop.ok"))


def _stop_snooping(ch: Creature) -> bool:
    """Finisce lo snoop che `ch` sta facendo (non quello che subisce). Ritorna se stava spiando qualcuno."""
    player = ch.player
    if player is None or player.snooping is None:
        return False
    player.snooping.snoop_by = None
    player.snooping = None
    return True


@command("unsnoop")
def unsnoop(character: Creature, *_: str) -> None:
    """Smetti di spiare un giocatore.
    usage: unsnoop
    """
    ch = character
    ch.message(ch.t(f"{P}.unsnoop.done" if _stop_snooping(ch) else f"{P}.unsnoop.nobody"))


# --- switch ------------------------------------------------------------------------------------------------------------


@command("switch")
def switch(character: Creature, *words: str) -> None:
    """Comandi un mob (che nessuno sta usando) al posto del tuo personaggio; `return` per tornare.
    usage: switch <mob>
    """
    ch = character
    player = ch.player
    if player is None or not isinstance(ch, Character):
        return
    word = words[0].lower() if words else ""
    pools = (ch.room.characters_present, list(_srv(ch).mobs.values()))
    victim = next((c for pool in pools for c in pool if isinstance(c, Mob) and word and any(k.startswith(word) for k in _keywords(c))), None)
    if not words:
        ch.message(ch.t(f"{P}.switch.who"))
    elif victim is None:
        ch.message(ch.t(f"{P}.switch.nobody"))
    elif player.snoop_by is not None or player.snooping is not None:
        ch.message(ch.t(f"{P}.switch.snoop"))
    elif victim.player is not None:
        ch.message(ch.t(f"{P}.switch.inuse"))
    elif max_level(victim) > max_level(ch) and max_level(ch) < IMPLEMENTOR:
        ch.message(ch.t(f"{P}.switch.powerful"))
    else:
        take_control(player, victim)
        log.info("%s comanda il mob %s (%s)", ch.name, victim.name, victim.vnum)
        player.tell(player.t(f"{P}.switch.ok"))


# --- string ------------------------------------------------------------------------------------------------------------

CHAR_FIELDS = {"name": "keywords", "short": "short_description", "long": "long_description", "description": "detailed_description", "title": "title"}
"""I campi di `string char`: nome (parole chiave) e descrizioni brevi e lunghe di un mob, titolo e descrizione di un giocatore."""
OBJ_FIELDS = {"name": "keywords", "short": "short_description", "long": "long_description"}
"""I campi di `string obj`."""
LONG_FIELDS = ("long", "description")
"""I campi che senza testo aprono l'editor a piu' righe (gli altri vogliono il testo sulla riga)."""


def _object_here(ch: Creature, word: str) -> Object | None:
    """Un oggetto nell'inventario, indossato o a terra, per parola chiave."""
    pool = [*ch.inventory, *ch.equipped.values(), *ch.room.objects_present]
    return next((o for o in pool if any(k.startswith(word.lower()) for k in o.keywords.lower().split())), None)


@async_command("string")
async def string_cmd(character: Creature, *words: str) -> None:
    """Cambia nome, descrizioni o titolo di una creatura o di un oggetto (senza testo apre l'editor per i campi lunghi).
    usage: string (char|obj) <nome> <campo: name short long description title> [testo]
    """
    ch = character
    if len(words) < 3 or words[0].lower()[:1] not in ("c", "m", "o"):
        ch.message(ch.t(f"{P}.string.usage"))
        return
    is_obj = words[0].lower().startswith("o")
    fields = OBJ_FIELDS if is_obj else CHAR_FIELDS
    field = next((f for f in fields if f.startswith(words[2].lower())), None)
    target = _object_here(ch, words[1]) if is_obj else _find_char(ch, words[1])
    text = " ".join(words[3:])
    if field is None:
        ch.message(ch.t(f"{P}.string.nofield"))
    elif target is None:
        ch.message(ch.t(f"{P}.string.nobody"))
    elif isinstance(target, Character) and field in ("name", "short", "long"):
        ch.message(ch.t(f"{P}.string.player_field"))
    elif isinstance(target, Mob) and field == "title":
        ch.message(ch.t(f"{P}.string.mob_title"))
    elif isinstance(target, Character) and field == "title" and max_level(target) > max_level(ch):
        ch.message(ch.t(f"{P}.string.higher"))
    elif not text and field not in LONG_FIELDS:
        ch.message(ch.t(f"{P}.string.need_text"))
    else:
        if not text:
            if ch.player is None:
                return
            edited = await ch.player.edit_text(ch.t(f"{P}.string.edit", field=field), max_length=2048)
            if edited is None:
                return
            text = edited
        _set_field(target, fields[field], text, field)
        log.info("%s cambia '%s' di %s", ch.name, field, getattr(target, "name", None) or getattr(target, "short_description", "?"))
        ch.message(ch.t(f"{P}.string.done"))


def _set_field(target: Creature | Object, attr: str, text: str, field: str) -> None:
    """Scrive `text` nel campo: sull'istanza di un oggetto va in `overrides` (il prototipo e' condiviso e resta com'e')."""
    if isinstance(target, Object):
        target.overrides[attr] = text
        return
    setattr(target, attr, text)
    if isinstance(target, Mob) and field == "short":
        target.name = text  # il nome mostrato nei messaggi segue la descrizione breve


# --- show --------------------------------------------------------------------------------------------------------------


@command("show")
def show(character: Creature, *words: str) -> None:
    """Elenca i dati del mondo: zone, mob e oggetti (per zona o nome), stanze (per zona, `death` o `private`), statistiche.
    usage: show (zones|mobiles|objects|rooms|stats) [zona|nome|death|private]
    """
    ch = character
    srv = _srv(ch)
    kind = words[0].lower() if words else ""
    arg = words[1] if len(words) > 1 else ""
    lines: list[str]
    if kind and "zones".startswith(kind):
        lines = [ch.t(f"{P}.show.zones_header")]
        for zone in sorted(srv.zone_manager.zones.values(), key=lambda z: z.vnum):
            lines.append(
                f"{zone.vnum:5d} {zone.name[:40]:<40} {zone.lifespan_minutes:4d}m {srv.zone_manager.ages.get(zone.vnum, 0):4d}m "
                f"{zone.bottom_vnum:6d}-{zone.top_vnum:<6d} {len(zone.rooms):5d} {zone.reset_mode.name.lower()}"
            )
    elif kind and ("mobiles".startswith(kind) or "objects".startswith(kind)):
        lines = _show_protos(ch, "mobiles".startswith(kind), arg)
    elif kind and "rooms".startswith(kind):
        lines = _show_rooms(ch, arg)
    elif kind and "stats".startswith(kind):
        lines = [ch.t(f"{P}.show.stats", players=len(srv.pcs), linkdead=len(srv.linkdead), mobs=len(srv.mobs),
                      zones=len(srv.zone_manager.zones), rooms=len(srv.zone_manager.rooms),
                      mob_protos=len(srv.mob_manager.mobs_protos), object_protos=len(srv.object_manager.objects_protos))]
    else:
        lines = [ch.t(f"{P}.show.usage")]
    if len(lines) > MAX_SHOW_LINES:
        lines = [*lines[:MAX_SHOW_LINES], ch.t(f"{P}.show.truncated", shown=MAX_SHOW_LINES, total=len(lines))]
    ch.tell(*lines)


def _zone_range(ch: Creature, arg: str) -> tuple[int, int] | None:
    """Gli estremi (inclusi) dei vnum della zona `arg` (il suo vnum), o `None` se non c'e'."""
    zone = _srv(ch).zone_manager.zones.get(int(arg)) if is_uint(arg) else None
    return (zone.bottom_vnum, zone.top_vnum) if zone else None


def _show_protos(ch: Creature, mobiles: bool, arg: str) -> list[str]:
    """Elenco dei prototipi di mob o oggetti di una zona (vnum) o con una parola chiave: vnum, quanti ce ne sono, nomi."""
    srv = _srv(ch)
    protos = srv.mob_manager.mobs_protos if mobiles else srv.object_manager.objects_protos
    if not arg:
        return [ch.t(f"{P}.show.need_arg")]
    bounds = _zone_range(ch, arg)
    if is_uint(arg) and bounds is None:
        return [ch.t(f"{P}.show.badzone")]
    existing: dict[int, int] = {}
    if mobiles:
        for mob in srv.mobs.values():
            existing[mob.vnum] = existing.get(mob.vnum, 0) + 1
    lines = [ch.t(f"{P}.show.protos_header")]
    for vnum in sorted(protos):
        proto = protos[vnum]
        if bounds is not None and not bounds[0] <= vnum <= bounds[1]:
            continue
        if bounds is None and not any(k.startswith(arg.lower()) for k in proto.keywords.lower().split()):
            continue
        lines.append(f"{vnum:6d} {existing.get(vnum, 0):4d}  {proto.keywords}")
    return lines


def _show_rooms(ch: Creature, arg: str) -> list[str]:
    """Elenco delle stanze di una zona (vnum), o quelle `death` o `private`: vnum, settore, nome e flag."""
    rooms = _srv(ch).zone_manager.rooms
    if not arg:
        return [ch.t(f"{P}.show.need_arg")]
    flag = "DEATH" if "death".startswith(arg.lower()) else "PRIVATE" if "private".startswith(arg.lower()) else None
    bounds = _zone_range(ch, arg) if flag is None else None
    if flag is None and bounds is None:
        return [ch.t(f"{P}.show.badzone")]
    lines = [ch.t(f"{P}.show.rooms_header")]
    for vnum in sorted(rooms):
        room = rooms[vnum]
        flags = [f.upper() for f in room.flags]
        if flag is not None and flag not in flags:
            continue
        if bounds is not None and not bounds[0] <= vnum <= bounds[1]:
            continue
        lines.append(f"{vnum:6d} {room.sector_type.name.lower():<12} {room.name} [{' '.join(flags)}]")
    return lines


# --- silence, wizlock --------------------------------------------------------------------------------------------------


@command("silence")
def silence(character: Creature, *_: str) -> None:
    """Vieta o riammette i canali a chi ha preso la forma di un mob; `noshout` toglie la parola a una persona.
    usage: silence
    """
    ch = character
    srv = _srv(ch)
    srv.silence = not srv.silence
    log.info("%s %s i canali a chi ha preso una forma", ch.name, "vieta" if srv.silence else "riammette")
    ch.message(ch.t(f"{P}.silence.{'enabled' if srv.silence else 'disabled'}"))


@command("wizlock")
def wizlock(character: Creature, *words: str) -> None:
    """Chiude il gioco a chi ha meno di LOW_IMMORTAL livelli (nessun personaggio nuovo): `wizlock on [messaggio]`, `off`.
    usage: wizlock [on [messaggio]|off]
    """
    ch = character
    srv = _srv(ch)
    action = words[0].lower() if words else ""
    if action in ("on", "all"):
        srv.wizlock, srv.wizlock_message = True, " ".join(words[1:])
        log.info("%s ha acceso WizLock", ch.name)
        ch.message(ch.t(f"{P}.wizlock.locked"))
    elif action == "off":
        srv.wizlock, srv.wizlock_message = False, ""
        log.info("%s ha spento WizLock", ch.name)
        ch.message(ch.t(f"{P}.wizlock.unlocked"))
    else:
        ch.message(ch.t(f"{P}.wizlock.{'status_on' if srv.wizlock else 'status_off'}"))
