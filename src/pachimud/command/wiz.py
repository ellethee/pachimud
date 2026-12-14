"""Comandi degli immortali: goto, at, transfer, force, purge, restore, slay, mload, oload, users,
disconnect, stealth, bamfin, bamfout, wizhelp."""

import asyncio
import inspect
from logging import getLogger
from typing import Any, cast

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.saving import MAX_MORT, is_immortal, max_level
from pachimud.common.helpers.tasks import spawn
from pachimud.fight.combat import stop_all_fighting_with, update_pos
from pachimud.mob.mob import Mob
from pachimud.server.announce import announce
from pachimud.zone.room.room import can_see

from .registry import COMMANDS, command, command_interceptor, intercepted
from pachimud.common.helpers.numbers import is_int, is_uint
from .parser import parse
from pachimud.character.saving import max_level

log = getLogger(__name__)

GROUP = "wiz"
GROUP_DESCRIPTION = "Immortali"

LOW_IMMORTAL = MAX_MORT + 1
CREATOR = 52
SAINT = 53
DEMIGOD = 54
LESSER_GOD = 55
SILLYLORD = 58
IMPLEMENTOR = 59
"""I livelli degli immortali."""


def _prefs(ch: Creature) -> list[str]:
    return cast(list[str], getattr(ch, "preferences", []))


def _keywords(c: Creature) -> list[str]:
    return (getattr(c, "keywords", "") or c.name).lower().split()


def _world(ch: Creature) -> list[Creature]:
    """Tutte le creature nel mondo: giocatori collegati e mob."""
    srv = cast(Any, ch.srv)
    pcs = [p.character for p in list(srv.pcs.values()) if getattr(p, "character", None) is not None]
    return [c for c in (*pcs, *srv.mobs.values()) if getattr(c, "room", None) is not None and not c.room.is_void]


def _find_char(ch: Creature, name: str) -> Creature | None:
    """La prima creatura nel mondo che `ch` vede e il cui nome o parole chiave iniziano
    per `name` (prima la stanza di `ch`, poi i giocatori, poi i mob)."""
    word = name.lower()
    here = [c for c in ch.room.characters_present if c is not ch]
    pcs = [c for c in _world(ch) if isinstance(c, Character)]
    for pool in (here, pcs, _world(ch)):
        found = next((c for c in pool if can_see(ch, c) and any(k.startswith(word) for k in _keywords(c))), None)
        if found:
            return found
    return None


def _run(ch: Creature, line: str) -> None:
    """Esegue `line` come se `ch` l'avesse scritta (un comando asincrono parte in coda)."""

    func, args = parse(line, max_level(ch))
    if func is None or intercepted(ch, func, args):
        return
    result = func(ch, *args)
    if inspect.isawaitable(result):
        spawn(cast(Any, result))


def _go(ch: Creature, vnum: int, stealth: bool) -> None:
    """Sposta `ch` nella stanza `vnum` con gli annunci di `goto` (`bamfout`/`bamfin` o i messaggi di serie)."""
    out = getattr(ch, "poofout", "")
    old = ch.room
    for other in old.characters_present:
        if other is not ch and (not stealth or can_see(other, ch)):
            other.message(other.t("commands.wiz.goto.out", player=ch.name) if not out else out.replace("$n", ch.name))
    if ch.fighting:
        stop_all_fighting_with(ch)
        ch.fighting = None
    ch.silent_move = True  # type: ignore[attr-defined]
    try:
        ch.move_to_room(vnum)
    finally:
        ch.silent_move = False  # type: ignore[attr-defined]
    entry = getattr(ch, "poofin", "")
    for other in ch.room.characters_present:
        if other is not ch and (not stealth or can_see(other, ch)):
            other.message(other.t("commands.wiz.goto.in", player=ch.name) if not entry else entry.replace("$n", ch.name))


@command("goto")
def goto(character: Creature, *words: str) -> None:
    """Va in una stanza (per numero) o da una creatura.
    usage: goto <stanza|nome>
    """
    ch = character
    srv = cast(Any, ch.srv)
    if not words:
        ch.message(ch.t("commands.wiz.goto.what"))
        return
    word = words[0]
    if is_uint(word):
        room = srv.room(int(word))
        if room.is_void:
            ch.message(ch.t("commands.wiz.goto.no_room"))
            return
        vnum = room.vnum
    elif (target := _find_char(ch, word)) is not None:
        vnum = target.room.vnum
    else:
        ch.message(ch.t("commands.wiz.goto.nobody"))
        return
    if "PRIVATE" in {f.upper() for f in srv.room(vnum).flags} and len(srv.room(vnum).characters_present) > 1:
        ch.message(ch.t("commands.wiz.goto.private"))
        return
    _go(ch, vnum, "stealth" in _prefs(ch))


@command("at")
def at(character: Creature, *words: str) -> None:
    """Esegue un comando in un'altra stanza o accanto a una creatura, senza spostarti davvero.
    usage: at <stanza|nome> <comando>
    """
    ch = character
    srv = cast(Any, ch.srv)
    if not words:
        ch.message(ch.t("commands.wiz.goto.what"))
        return
    word = words[0]
    if is_uint(word):
        dest = srv.room(int(word))
        if dest.is_void:
            ch.message(ch.t("commands.wiz.goto.no_room"))
            return
    elif (target := _find_char(ch, word)) is not None:
        dest = target.room
    else:
        ch.message(ch.t("commands.wiz.goto.nobody"))
        return
    origin = ch.room
    origin.characters_present.remove(ch)
    dest.characters_present.append(ch)
    ch.room = dest
    try:
        _run(ch, " ".join(words[1:]))
    finally:
        if ch in dest.characters_present:  # torna indietro solo se e' ancora dov'era
            dest.characters_present.remove(ch)
            origin.characters_present.append(ch)
            ch.room = origin


@command("transfer")
def transfer(character: Creature, *words: str) -> None:
    """Porta qui una creatura (o `all`: tutti i giocatori).
    usage: transfer <nome|all>
    """
    ch = character
    if not words:
        ch.message(ch.t("commands.wiz.transfer.who"))
        return
    if words[0].lower() == "all":
        victims = [c for c in _world(ch) if isinstance(c, Character) and c is not ch]
    else:
        found = _find_char(ch, words[0])
        victims = [found] if found else []
        if not victims:
            ch.message(ch.t("commands.wiz.transfer.nobody"))
            return
    for victim in victims:
        victim.room.echo("commands.wiz.transfer.out", exclude=[victim], player=victim.name)
        victim.silent_move = True  # type: ignore[attr-defined]
        try:
            victim.move_to_room(ch.room.vnum)
        finally:
            victim.silent_move = False  # type: ignore[attr-defined]
        victim.room.echo("commands.wiz.transfer.in", exclude=[victim], player=victim.name)
        victim.message(victim.t("commands.wiz.transfer.you", player=ch.name))
    ch.message(ch.t("commands.wiz.ok"))


@command("force")
def force(character: Creature, *words: str) -> None:
    """Obbliga una creatura (o `all`: tutti i giocatori) a eseguire un comando.
    usage: force <nome|all> <comando>
    """
    ch = character
    if len(words) < 2:
        ch.message(ch.t("commands.wiz.force.what"))
        return
    line = " ".join(words[1:])
    if words[0].lower() == "all":
        victims = [c for c in _world(ch) if isinstance(c, Character) and c is not ch]
    else:
        found = _find_char(ch, words[0])
        if found is None:
            ch.message(ch.t("commands.wiz.force.nobody"))
            return
        victims = [found]
    for victim in victims:
        if not victim.is_mob and max_level(ch) <= max_level(victim):
            if can_see(ch, victim):
                ch.message(ch.t("commands.wiz.force.cannot"))
            continue
        if "stealth" not in _prefs(ch):
            victim.message(victim.t("commands.wiz.force.victim", player=ch.name, command=line, player_gender=ch.gender))
        _run(victim, line)
    ch.message(ch.t("commands.wiz.ok"))


def _extract(creature: Creature) -> None:
    """La creatura esce dal gioco (un mob sparisce, un giocatore viene scollegato)."""
    stop_all_fighting_with(creature)
    creature.fighting = None
    creature.detach()
    srv = cast(Any, creature.srv)
    if isinstance(creature, Mob):
        srv.mob_manager.mobs.pop(getattr(creature, "instance_id", None), None)
    if creature in creature.room.characters_present:
        creature.room.characters_present.remove(creature)
    player = getattr(creature, "player", None)
    if player is not None and not isinstance(creature, Mob):
        player.close()


@command("purge")
def purge(character: Creature, *words: str) -> None:
    """Distrugge una creatura o un oggetto qui; senza argomenti ripulisce la stanza (dal livello DEMIGOD).
    usage: purge [nome]
    """
    ch = character
    room = ch.room
    if words:
        victim = next((c for c in room.characters_present if c is not ch and can_see(ch, c)
                       and any(k.startswith(words[0].lower()) for k in _keywords(c))), None)
        if victim is not None:
            if isinstance(victim, Character) and max_level(ch) < IMPLEMENTOR:
                ch.message(ch.t("commands.wiz.purge.cannot"))
                return
            room.echo("commands.wiz.purge.victim", exclude=[ch, victim], player=ch.name, target=victim.name)
            _extract(victim)
        else:
            obj = next((o for o in room.objects_present if any(k.startswith(words[0].lower()) for k in o.keywords.lower().split())), None)
            if obj is None:
                ch.message(ch.t("commands.wiz.purge.nothing"))
                return
            room.echo("commands.wiz.purge.object", exclude=[ch], player=ch.name, object=obj.short_description)
            room.objects_present.remove(obj)
        ch.message(ch.t("commands.wiz.ok"))
    elif max_level(ch) >= DEMIGOD:
        room.echo("commands.wiz.purge.room", exclude=[ch], player=ch.name)
        room.echo("commands.wiz.purge.cleaner")
        for creature in [c for c in room.characters_present if isinstance(c, Mob)]:
            _extract(creature)
        room.objects_present.clear()


@command("restore")
def restore(character: Creature, *words: str) -> None:
    """Cura del tutto una creatura (punti ferita, mana, movimento, fame e sete).
    usage: restore <nome>
    """
    ch = character
    if not words:
        ch.message(ch.t("commands.wiz.restore.who"))
        return
    victim = _find_char(ch, words[0])
    if victim is None:
        ch.message(ch.t("commands.wiz.restore.nobody"))
        return
    victim.hit_points_current, victim.mana_current, victim.move_current = victim.hit_points_max, victim.mana_max, victim.move_max
    if isinstance(victim, Character):
        victim.hunger = victim.thirst = -1 if is_immortal(victim) else 24
        if is_immortal(victim):
            victim.drunk = -1
    update_pos(victim)
    ch.message(ch.t("commands.wiz.restore.done"))
    if isinstance(victim, Character) and "stealth" not in _prefs(ch):
        victim.message(victim.t("commands.wiz.restore.victim", player=ch.name))


@command("slay")
def slay(character: Creature, *words: str) -> None:
    """Uccide all'istante una creatura qui.
    usage: slay <nome>
    """
    ch = character
    victim = next((c for c in ch.room.characters_present if c is not ch and can_see(ch, c)
                   and words and any(k.startswith(words[0].lower()) for k in _keywords(c))), None)
    if not words:
        ch.message(ch.t("commands.wiz.slay.who"))
    elif victim is None:
        ch.message(ch.t("commands.wiz.slay.nobody"))
    elif isinstance(victim, Character) and max_level(victim) >= max_level(ch):
        victim.message(victim.t("commands.wiz.slay.tried", player=ch.name))
        ch.message(ch.t("commands.wiz.slay.cannot"))
    else:
        ch.qrm(to_me="commands.wiz.slay.player", to_target=(victim, "commands.wiz.slay.victim"), to_room="commands.wiz.slay.room",
               params={"target": victim.name})
        victim.die(ch)


@command("mload")
def mload(character: Creature, *words: str) -> None:
    """Crea un mob dal suo vnum nella stanza.
    usage: mload <vnum>
    """
    ch = character
    srv = cast(Any, ch.srv)
    vnum = int(words[0]) if words and is_uint(words[0]) else -1
    mob = srv.mob_manager.get_new_instance(vnum) if vnum >= 0 else None
    if mob is not None:
        mob.silent_move = True  # type: ignore[attr-defined]
    if not words:
        ch.message(ch.t("commands.wiz.mload.what"))
    elif mob is None:
        ch.message(ch.t("commands.wiz.mload.none"))
    else:
        mob.move_to_room(ch.room.vnum)
        mob.silent_move = False  # type: ignore[attr-defined]
        ch.room.echo("commands.wiz.mload.room", exclude=[ch, mob], player=ch.name, target=mob.name)
        ch.message(ch.t("commands.wiz.ok"))


@command("oload")
def oload(character: Creature, *words: str) -> None:
    """Crea un oggetto dal suo vnum (in mano a te, o `oload <vnum> room` per terra).
    usage: oload <vnum> [room]
    """
    ch = character
    srv = cast(Any, ch.srv)
    if not words or not is_uint(words[0]):
        ch.message(ch.t("commands.wiz.oload.what"))
        return
    try:
        obj = srv.object_manager.get_new_instance(int(words[0]))
    except ValueError:
        ch.message(ch.t("commands.wiz.oload.none"))
        return
    if len(words) > 1 and words[1].lower() == "room":
        ch.room.objects_present.append(obj)
    else:
        ch.inventory.append(obj)
    ch.room.echo("commands.wiz.oload.room", exclude=[ch], player=ch.name, object=obj.short_description)
    ch.message(ch.t("commands.wiz.ok"))


@command("users")
def users(character: Creature, *_: str) -> None:
    """Elenca le connessioni: giocatore, stanza e indirizzo."""
    srv = cast(Any, character.srv)
    lines = [character.t("commands.wiz.users.header")]
    for player in list(srv.pcs.values()):
        who = getattr(player, "character", None)
        peer = player.writer.get_extra_info("peername") if getattr(player, "writer", None) else None
        host = peer[0] if peer else "?"
        lines.append(f"{(who.name if who else '(login)'):<20} {(who.room.vnum if who and not who.room.is_void else '-')!s:<8} {host}")
    character.tell(*lines)


@command("disconnect")
def disconnect(character: Creature, *words: str) -> None:
    """Chiude la connessione di un giocatore.
    usage: disconnect <nome>
    """
    ch = character
    victim = next((c for c in _world(ch) if isinstance(c, Character) and words and c.name.lower().startswith(words[0].lower())), None)
    if not words:
        ch.message(ch.t("commands.wiz.disconnect.who"))
    elif victim is None or victim is ch:
        ch.message(ch.t("commands.wiz.disconnect.nobody"))
    elif max_level(victim) >= max_level(ch):
        ch.message(ch.t("commands.wiz.disconnect.cannot"))
    elif victim.player is not None:
        victim.player.close()
        ch.message(ch.t("commands.wiz.ok"))


@command("stealth")
def stealth(character: Character, *_: str) -> None:
    """Attiva o disattiva il modo furtivo: i tuoi spostamenti e i tuoi interventi non vengono annunciati."""
    prefs = _prefs(character)
    on = "stealth" not in prefs
    character.preferences = [*prefs, "stealth"] if on else [p for p in prefs if p != "stealth"]
    character.message(character.t(f"commands.wiz.stealth.{'on' if on else 'off'}"))


def _poof(character: Character, attr: str, words: tuple[str, ...]) -> None:
    """`bamfin` / `bamfout`: il testo con cui arrivi o te ne vai con `goto` (`$n` e' il tuo nome); vuoto lo toglie."""
    text = " ".join(words).strip()
    setattr(character, attr, text)
    character.message(character.t(f"commands.wiz.{'bamfin' if attr == 'poofin' else 'bamfout'}.{'set' if text else 'cleared'}"))


@command("bamfin")
def bamfin(character: Character, *words: str) -> None:
    """Imposta il messaggio con cui arrivi usando `goto`.
    usage: bamfin <testo>
    """
    _poof(character, "poofin", words)


@command("bamfout")
def bamfout(character: Character, *words: str) -> None:
    """Imposta il messaggio con cui te ne vai usando `goto`.
    usage: bamfout <testo>
    """
    _poof(character, "poofout", words)


@command("wizhelp")
def wizhelp(character: Creature, *_: str) -> None:
    """Elenca i comandi riservati agli immortali che puoi usare."""
    level = max_level(character)
    names = sorted(n for n, f in COMMANDS.items() if MAX_MORT < getattr(f, "min_level", 0) <= level and n[:1].isalnum())
    rows = [" ".join(f"{n:<12}" for n in names[i : i + 6]).rstrip() for i in range(0, len(names), 6)]
    character.tell(character.t("commands.wiz.wizhelp.header"), "", *rows)


@command("invisible")
def invisible(character: Character, *words: str) -> None:
    """Diventi invisibile a chi ha meno livelli di te (`invisible [livello]`); senza argomenti si alterna.
    usage: invisible [livello]
    """
    ch = character
    if words and is_int(words[0]):
        level = max(0, int(words[0]))
        if level > max_level(ch) and level > 59:
            level = max_level(ch)
        ch.invis_level = level  # type: ignore[attr-defined]
        ch.message(ch.t("commands.wiz.invisible.level", level=level))
    elif getattr(ch, "invis_level", 0) > 0:
        ch.invis_level = 0  # type: ignore[attr-defined]
        ch.message(ch.t("commands.wiz.invisible.off"))
    else:
        ch.invis_level = LOW_IMMORTAL  # type: ignore[attr-defined]
        ch.message(ch.t("commands.wiz.invisible.on"))


@command("freeze")
def freeze(character: Character, *words: str) -> None:
    """Congela un giocatore (non può fare più nulla) o lo scongela.
    usage: freeze <nome>
    """
    ch = character
    victim = next((c for c in _world(ch) if words and isinstance(c, Character) and c.name.lower().startswith(words[0].lower())), None)
    if not words:
        ch.message(ch.t("commands.wiz.freeze.who"))
    elif victim is None:
        ch.message(ch.t("commands.wiz.freeze.nobody"))
    elif max_level(victim) >= max_level(ch):
        ch.message(ch.t("commands.wiz.freeze.cannot"))
    else:
        prefs = _prefs(victim)
        on = "frozen" not in prefs
        victim.preferences = [*prefs, "frozen"] if on else [p for p in prefs if p != "frozen"]
        victim.message(victim.t(f"commands.wiz.freeze.victim_{'on' if on else 'off'}"))
        ch.message(ch.t(f"commands.wiz.freeze.player_{'on' if on else 'off'}"))


@command_interceptor
def frozen(character: Creature, func: Any, args: list[str]) -> bool:
    """Un giocatore congelato non puo' fare nulla."""
    if "frozen" in _prefs(character):
        character.message(character.t("commands.wiz.freeze.blocked"))
        return True
    return False


COUNTDOWN_MARKS = (600, 300, 120, 60, 30, 10, 5)
"""Secondi mancanti a cui il conto alla rovescia di `shutdown <secondi>` ripete l'avviso a tutti."""


@command("shutdow")
def shutdow(character: Creature, *_: str) -> None:
    """Prende le abbreviazioni (`shut`...), perche' `shutdown` va scritto per intero. Registrato prima di
    `shutdown`: le abbreviazioni trovano lui."""
    character.message(character.t("commands.wiz.shutdow.message"))


def _stop(srv: Any, name: str, reboot: bool) -> None:
    """Annuncia a tutti lo spegnimento (o il riavvio) e ferma il gioco: l'arresto ordinato di
    `run_server` avvisa, salva tutto ed esce col codice giusto."""
    srv.shutdown_countdown = None
    srv.reboot = reboot
    log.warning("%s ordinato da %s.", "Riavvio" if reboot else "Spegnimento", name)
    announce(srv, f"commands.wiz.shutdown.{'reboot' if reboot else 'now'}", name=name)
    srv.stop_event.set()


async def _countdown(srv: Any, name: str, reboot: bool, seconds: int) -> None:
    """Il conto alla rovescia di `shutdown <secondi>`: l'avviso a tutti subito e a ogni `COUNTDOWN_MARKS`, poi `_stop`."""
    loop = asyncio.get_running_loop()
    end = loop.time() + seconds
    for left in (seconds, *(m for m in COUNTDOWN_MARKS if m < seconds)):
        await asyncio.sleep(end - left - loop.time())
        announce(srv, f"commands.wiz.shutdown.{'reboot_in' if reboot else 'shutdown_in'}", seconds=left, name=name)
    await asyncio.sleep(end - loop.time())
    _stop(srv, name, reboot)


@command("shutdown")
def shutdown(character: Creature, *words: str) -> None:
    """Spegne o riavvia il gioco, subito o dopo un conto alla rovescia annunciato a tutti; `cancel` annulla il conto alla rovescia.
    usage: shutdown [reboot] [secondi] | shutdown cancel
    """
    if not isinstance(character, Character):  # anche un immortale dentro un mob (`switch`)
        return
    srv = cast(Any, character.srv)
    countdown: asyncio.Task[None] | None = srv.shutdown_countdown
    pending = countdown is not None and not countdown.done()
    args = [w.lower() for w in words]
    if args == ["cancel"]:
        if countdown is not None and pending:
            countdown.cancel()
            srv.shutdown_countdown = None
            log.warning("Spegnimento annullato da %s.", character.name)
            announce(srv, "commands.wiz.shutdown.cancelled", name=character.name)
        else:
            character.message(character.t("commands.wiz.shutdown.nothing"))
        return
    reboot = args[:1] == ["reboot"]
    rest = args[1:] if reboot else args
    if len(rest) > 1 or (rest and not is_uint(rest[0])):
        character.message(character.t("commands.wiz.shutdown.size"))
    elif pending:
        character.message(character.t("commands.wiz.shutdown.pending"))
    elif seconds := int(rest[0]) if rest else 0:
        log.warning("%s fra %s s chiesto da %s.", "Riavvio" if reboot else "Spegnimento", seconds, character.name)
        srv.shutdown_countdown = spawn(_countdown(srv, character.name, reboot, seconds))
    else:
        _stop(srv, character.name, reboot)


@command("beep")
def beep(character: Character, *words: str) -> None:
    """Fa suonare il campanello a un giocatore; senza nome accende o spegne il tuo (`nobeep`).
    usage: beep [nome]
    """
    ch = character
    if not words:
        prefs = _prefs(ch)
        off = "nobeep" not in prefs
        ch.preferences = [*prefs, "nobeep"] if off else [p for p in prefs if p != "nobeep"]
        ch.message(ch.t(f"commands.wiz.beep.{'off' if off else 'on'}"))
        return
    victim = next((c for c in _world(ch) if isinstance(c, Character) and c.name.lower().startswith(words[0].lower())), None)
    if victim is None:
        ch.message(ch.t("commands.wiz.beep.nobody"))
    elif "nobeep" in _prefs(victim):
        ch.message(ch.t("commands.wiz.beep.refused", target=victim.name))
    else:
        victim.write("\a")
        ch.message(ch.t("commands.wiz.beep.done", target=victim.name))
