"""Comandi vari: preferenze (brief, compact), informazioni (commands, news, credits, info, wizlist, world, levels),
report, bug/idea/typo, qui, leave, junk, split, gtell, gwho, stopfight, highfive, insult, pray."""

import time
from datetime import datetime
from importlib.metadata import version
from pathlib import Path
from random import randint
from statistics import fmean
from typing import Any, cast

from pachimud.character import equipment as eq
from pachimud.character import preferences as settings
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position, Sex
from pachimud.character.classes.abilities import has_ability
from pachimud.character.saving import MAX_MORT, is_immortal, max_level
from pachimud.character.soundproof import apply_soundproof, check_soundproof
from pachimud.fight.combat import group_members, set_wait, stop_fighting, violence_pulses
from pachimud.skill.effects import apply_affect
from pachimud.zone.room.enums import DoorFlag
from pachimud.zone.room.room import can_see, seen_as

from .args import MaybeCritter
from .catalog import CATEGORIES, columns, command_names
from .pager import paginate
from .registry import COMMANDS, command
from pachimud.common.helpers.numbers import is_int, is_uint
from pachimud.transport.service import alight
from .movement import move
from .equipment import _find
from pachimud.character.leveling import gain_exp
from .movement import MOVE_COST, move
from pachimud.zone.room.enums import Direction
from pachimud.mob.behavior import has
from pachimud.server.metrics import snapshot
from pachimud.server.tick import BUDGET_MS

GROUP = "misc"
GROUP_DESCRIPTION = "Comandi vari"

JUNK_MAX_VALUE = 1000
"""Valore massimo che un solo oggetto dà con `junk`."""
PRAYER_HOURS = 24
"""Durata, in tick, dell'effetto `PRAYER`: una preghiera al giorno."""
STARTED_AT = time.time()
"""Istante di avvio del processo."""


def _prefs(ch: Creature) -> list[str]:
    return cast(list[str], getattr(ch, "preferences", []))


@command("commands")
async def commands_cmd(character: Creature, *words: str) -> None:
    """Elenca i comandi che puoi usare per categoria (`comandi [0-13]`): senza numero il menu delle categorie.
    usage: commands [categoria 0-13]
    """
    if not words:
        character.tell(*character.t("commands.misc.commands.menu").split("\n"))
        return
    if not is_uint(words[0]) or int(words[0]) > len(CATEGORIES):
        character.message(character.t("commands.misc.commands.invalid"))
        return
    category = int(words[0])
    header = (character.t("commands.misc.commands.in_category", name=character.t(f"commands.misc.commands.category.{category}"))
              if category else character.t("commands.misc.commands.all"))
    await paginate(character, [header, "", *columns(command_names(character, category))])


@command("world")
def world(character: Creature, *_: str) -> None:
    """Informazioni sul mondo: avvio, ora, indice di attesa, stanze, zone, creature e giocatori; agli immortali
    anche i flag di sistema e le metriche del server (`server/metrics.py`, docs/osservabilita.md)."""
    srv = cast(Any, character.srv)
    lag = getattr(getattr(srv, "ticker", None), "timings", {}).get("lag")
    lines = [
        character.t("commands.misc.world.base", version=version("pachimud")),
        character.t("commands.misc.world.started", time=datetime.fromtimestamp(STARTED_AT).strftime("%a %b %d %H:%M:%S %Y")),
        character.t("commands.misc.world.now", time=datetime.now().strftime("%a %b %d %H:%M:%S %Y")),
        character.t("commands.misc.world.lag", ms=round(fmean(lag.recent), 1) if lag and lag.recent else "-"),  # una media
    ]
    if is_immortal(character):
        flags = [f for f in ("nokill", "noportal", "noastral", "nosummon") if getattr(srv, f, False)]
        lines.append(character.t("commands.misc.world.flags", flags=", ".join(flags) or "-"))
    lines += [
        character.t("commands.misc.world.rooms", count=len(srv.rooms)),
        character.t("commands.misc.world.zones", count=len(srv.zones)),
        character.t("commands.misc.world.mobs", count=len(srv.mobs)),
        character.t("commands.misc.world.players", count=len(srv.pcs)),
    ]
    if is_immortal(character):
        stats = snapshot(srv)
        shown, uptime = {k: "-" if v is None else v for k, v in stats.items()}, stats["uptime_s"]
        lines += ["", *(character.t(f"commands.misc.world.metrics.{key}", **shown, budget=BUDGET_MS,
                                    uptime=f"{uptime // 3600}:{uptime // 60 % 60:02d}:{uptime % 60:02d}")
                        for key in ("players", "commands", "logins", "saves", "pulse", "process"))]
    character.tell(*lines)


@command("levels")
async def levels(character: Character, *words: str) -> None:
    """Esperienza e titolo di ogni livello di una classe (`levels <classe>`), a pagine.
    usage: levels <classe>
    """
    if not words:
        character.message(character.t("commands.misc.levels.which"))
        return
    word = words[0].lower()
    classes = cast(Any, character.srv).class_manager.classes
    found = next((c for c in classes.values() if c.class_id.lower().startswith(word) or c.abbreviation.lower() == word
                  or character.t(f"class.{c.class_id}.name").lower().startswith(word)), None)
    if found is None:
        character.message(character.t("commands.misc.levels.unknown", name=words[0]))
        return
    race = character.race
    top = min(race.class_limit(found.class_id) if race else len(found.exp_per_level) - 2, len(found.exp_per_level) - 2)
    female = character.sex == Sex.FEMALE
    dots = lambda n: f"{n:,}".replace(",", ".")  # noqa: E731 - migliaia col punto
    lines = [character.t("commands.misc.levels.title", name=character.t(f"class.{found.class_id}.name").upper()), ""]
    for level in range(1, top + 1):
        title = found.titles[level] if level < len(found.titles) else None
        label = (title.female if female else title.male) if title else ""
        last = level == len(found.exp_per_level) - 2
        start, end = found.exp_per_level[level], found.exp_per_level[level + 1]
        lines.append(f"[{level:>2}] {dots(start):>11} {' ' if last else '-'} {'' if last else dots(end):>11}  [{0 if last else dots(end - start):>10}] : {label}")
    await paginate(character, lines)


@command("report")
def report(character: Character, *_: str) -> None:
    """Dichiara alla stanza le tue condizioni (punti ferita, mana e movimento in percentuale)."""
    if apply_soundproof(character):
        return

    def pct(cur: int, top: int) -> int:
        return int(cur / top * 100 + 0.5) if top else 0

    if character.hit_points_current > character.hit_points_max or character.mana_current > character.mana_max or character.move_current > character.move_max:
        character.message(character.t("commands.misc.report.cannot"))
        return
    params = {"hp": pct(character.hit_points_current, character.hit_points_max), "mana": pct(character.mana_current, character.mana_max),
              "mv": pct(character.move_current, character.move_max)}
    character.qrm(to_me="commands.misc.report.player", to_room="commands.misc.report.room", params=params)


NOTE_MAX_LINE = 500
"""Caratteri massimi di una segnalazione (`bug`, `idea`, `typo`)."""
NOTE_MAX_FILE = 1024 * 1024
"""Dimensione massima di `<kind>.txt`: oltre, le segnalazioni si rifiutano (`reports_dir` non deve poter riempire il disco)."""


def _note(character: Creature, kind: str, words: tuple[str, ...], with_room: bool) -> None:
    """Accoda una segnalazione (`bug`, `idea`, `typo`) al file `<kind>.txt` della cartella `reports_dir`."""
    text = " ".join(words).strip()
    if not text:
        character.message(character.t(f"commands.misc.{kind}.what"))
        return
    cfg = getattr(character.srv, "cfg", None)
    folder = Path(getattr(cfg, "reports_dir", "reports"))
    place = f"[{character.room.vnum}]" if with_room else ""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{kind}.txt"
        if path.exists() and path.stat().st_size > NOTE_MAX_FILE:
            raise OSError("file delle segnalazioni pieno")
        with open(path, "a", encoding="utf-8") as fh:  # shortcut: scrittura sincrona ma di una riga con tetto, niente thread
            fh.write(f"**{character.name}{place}: {text[:NOTE_MAX_LINE]}\n")
    except OSError:
        character.message(character.t(f"commands.misc.{kind}.error"))
        return
    character.message(character.t(f"commands.misc.{kind}.done"))


@command("bug")
def bug(character: Character, *words: str) -> None:
    """Segnala un errore del gioco.
    usage: bug <descrizione>
    """
    _note(character, "bug", words, True)


@command("idea")
def idea(character: Character, *words: str) -> None:
    """Propone un'idea.
    usage: idea <testo>
    """
    _note(character, "idea", words, False)


@command("typo")
def typo(character: Character, *words: str) -> None:
    """Segnala un errore di battitura nel gioco.
    usage: typo <testo>
    """
    _note(character, "typo", words, True)


@command("qui")
def qui(character: Creature, *_: str) -> None:
    """Per uscire bisogna scrivere `quit` per intero."""
    character.message(character.t("commands.misc.qui.message"))


@command("leave")
def leave(character: Creature, *_: str) -> None:
    """Esce all'aperto da una stanza al chiuso."""

    if alight(character):  # a bordo di una carrozza o di un battello si scende alla fermata
        return
    if "INDOORS" not in {f.upper() for f in character.room.flags}:
        character.message(character.t("commands.misc.leave.outside"))
        return
    for direction, exit_ in character.room.exits.items():
        target = exit_.target_room
        closed = exit_.door_flag != DoorFlag.NONE and not exit_.is_open
        if target is not None and not closed and "INDOORS" not in {f.upper() for f in target.flags}:
            move(character, direction.name.lower())
            return
    character.message(character.t("commands.misc.leave.none"))


@command("junk")
def junk(character: Character, *words: str) -> None:
    """Butta via un oggetto (o `all.<nome>`, `<n>.<nome>`) e ne ricava qualche moneta.
    usage: junk <oggetto>
    """

    if not words:
        character.message(character.t("commands.misc.junk.what"))
        return
    word = words[0]
    count_limit = 1
    if word.lower().startswith("all."):
        count_limit, word = -1, word[4:]
    elif "." in word and is_uint(word.split(".", 1)[0]):
        count_limit, word = int(word.split(".", 1)[0]), word.split(".", 1)[1]
    value = count = 0
    while count_limit != 0:
        item = _find(character.inventory, word)
        if item is None:
            break
        if item.no_drop and not is_immortal(character):
            character.message(character.t("commands.misc.junk.cursed"))
            return
        if eq.clan_refuses(character, item):
            character.message(character.t("commands.misc.junk.clan"))
            return
        value += min(JUNK_MAX_VALUE, max(item.cost // 4, 1))
        character.inventory.remove(item)
        count += 1
        count_limit -= 1 if count_limit > 0 else 0
    if not count:
        character.message(character.t("commands.misc.junk.nothing"))
        return
    key = "many" if count > 1 else "one"
    character.qrm(to_me=f"commands.misc.junk.player.{key}", to_room="commands.misc.junk.room", params={"what": word, "count": count})
    value //= 2
    if value:
        character.message(character.t("commands.misc.junk.reward"))
        if max_level(character) < 3:

            gain_exp(character, min(100, value))
        else:
            character.gold += value


@command("split")
def split(character: Creature, *words: str) -> None:
    """Divide le monete fra i membri del gruppo presenti nella stanza.
    usage: split <monete>
    """
    t = character.t
    if not words:
        character.message(t("commands.misc.split.what"))
        return
    amount = int(words[0]) if is_int(words[0]) else 0
    if amount < 0:
        character.message(t("commands.misc.split.negative"))
    elif amount == 0:
        character.message(t("commands.misc.split.zero"))
    elif character.gold < amount:
        character.message(t("commands.misc.split.poor"))
    else:
        members = group_members(character)
        if len(members) < 2:
            character.message(t("commands.misc.split.alone"))
            return
        share, extra = divmod(amount, len(members))
        if share == 0:
            character.message(t("commands.misc.split.few"))
            return
        character.gold += -amount + share + extra
        character.message(t("commands.misc.split.done", amount=amount, share=share + extra))
        for other in members:
            if other is not character:
                other.gold += share
                other.message(other.t("commands.misc.split.other", player=character.name, amount=amount, share=share))


@command("gtell")
def gtell(character: Creature, *words: str) -> None:
    """Parla al tuo gruppo, ovunque sia.
    usage: gtell <messaggio>
    """
    if apply_soundproof(character):
        return
    text = " ".join(words).strip()
    if not text:
        character.message(character.t("commands.misc.gtell.what"))
        return
    if not character.grouped:
        character.message(character.t("commands.misc.gtell.nogroup"))
        return
    leader = character.following if character.following and character.grouped else character
    for member in (leader, *leader.followers):
        if member is character or not member.grouped or member.player is None or check_soundproof(member):
            continue
        member.message(member.t("commands.misc.gtell.other", sender=seen_as(member, character), message=text))
    if "echo" in _prefs(character) or character.is_mob:
        character.message(character.t("commands.misc.gtell.player", message=text))


@command("gwho")
def gwho(character: Creature, *_: str) -> None:
    """Elenca i gruppi di avventurieri collegati."""
    srv = cast(Any, character.srv)
    lines = [character.t("commands.misc.gwho.header")]
    for player in list(srv.pcs.values()):
        head = getattr(player, "character", None)
        if head is None or head.following is not None or not head.grouped or not head.group_name or not can_see(character, head):
            continue
        lines.append(f"          {head.group_name}")
        lines.append(head.name)
        lines += [f.name if can_see(character, f) else character.t("someone") for f in head.followers if f.grouped and not f.is_mob]
    lines += ["", character.t("commands.misc.gwho.footer")]
    character.tell(*lines)


@command("stopfight")
def stopfight(character: Creature, *_: str) -> None:
    """Smetti di combattere (non in berserk)."""
    if not character.fighting:
        character.message(character.t("commands.misc.stopfight.none"))
    elif character.is_affected("BERSERK"):
        character.message(character.t("commands.misc.stopfight.berserk"))
    else:
        stop_fighting(character)
        set_wait(character, violence_pulses(character))
        character.qrm(to_me="commands.misc.stopfight.player", to_room="commands.misc.stopfight.room")


@command("highfive")
def highfive(character: Creature, target: MaybeCritter = None, *_: str) -> None:
    """Batti il cinque a qualcuno nella stanza.
    usage: highfive <chi>
    """
    if target is None:
        character.message(character.t("commands.misc.highfive.nobody"))
        return
    character.qrm(to_me="commands.misc.highfive.player", to_target=(target, "commands.misc.highfive.target"), to_room="commands.misc.highfive.room")


@command("insult")
def insult(character: Creature, target: MaybeCritter = None, *words: str) -> None:
    """Insulta qualcuno nella stanza.
    usage: insult <chi>
    """
    if target is None:
        character.message(character.t("commands.misc.insult.nobody" if not words else "commands.misc.insult.cant_hear"))
        return
    if target is character:
        character.message(character.t("commands.misc.insult.self"))
        return
    roll = randint(0, 2)
    if roll == 0:
        both = "male_male" if character.sex == Sex.MALE and target.sex == Sex.MALE else "male_other" if character.sex == Sex.MALE else \
            "female_male" if target.sex == Sex.MALE else "female_other"
        key = both
    else:
        key = "mother" if roll == 1 else "lost"
    character.message(character.t("commands.misc.insult.player", target=target.name))
    target.message(target.t(f"commands.misc.insult.target.{key}", player=character.name))
    character.room.echo("commands.misc.insult.room", exclude=[character, target], player=character.name, target=target.name)


@command("pray")
def pray(character: Character, *words: str) -> None:
    """Prega un dio: se ti ascolta lo senti dire agli immortali. Una volta al giorno.
    usage: pray <dio> <preghiera>
    """
    if "PRAYER" in character.affects:
        character.message(character.t("commands.misc.pray.already"))
        return
    text = " ".join(words).strip()
    if not text:
        character.message(character.t("commands.misc.pray.what"))
        return
    chance = int(max_level(character) * 1.5)
    if has_ability(character, "prayer"):
        chance += 10
    character.qrm(to_me="commands.misc.pray.player", to_room="commands.misc.pray.room")
    if chance > randint(1, 101):
        for player in list(cast(Any, character.srv).pcs.values()):
            god = getattr(player, "character", None)
            if god is not None and god is not character and max_level(god) > MAX_MORT and "noshout" not in _prefs(god):
                god.message(god.t("commands.misc.pray.god", player=character.name, message=text))
    apply_affect(character, "PRAYER", PRAYER_HOURS, {})


@command("telepathy")
def telepathy(character: Creature, *words: str) -> None:
    """Manda un pensiero a un giocatore ovunque sia (psionici, o chi ha `TELEPATHY`); costa 5 mana.
    usage: telepathy <chi> <pensiero>
    """
    ch = character
    t = ch.t
    gifted = ch.is_affected("TELEPATHY")
    if not has_ability(ch, "psionic") and not gifted:
        ch.message(t("commands.misc.telepathy.not_psi"))
    elif ch.mana_current < 5 and not gifted:
        ch.message(t("commands.misc.telepathy.no_mana"))
    elif len(words) < 2:
        ch.message(t("commands.misc.telepathy.who"))
    else:
        pcs = [p.character for p in cast(Any, ch.srv).pcs.values() if getattr(p, "character", None) is not None]
        victim = next((c for c in pcs if c.name.lower().startswith(words[0].lower()) and can_see(ch, c)), None)
        message = " ".join(words[1:])
        if victim is None:
            ch.message(t("commands.misc.telepathy.nobody"))
        elif victim is ch:
            ch.message(t("commands.misc.telepathy.self"))
        elif victim.position == Position.SLEEPING and not is_immortal(ch):
            ch.message(t("commands.misc.telepathy.asleep", target=victim.name))
        elif "notell" in _prefs(victim) and not is_immortal(ch):
            ch.message(t("commands.misc.telepathy.deaf", target=victim.name))
        else:
            if not gifted and not is_immortal(ch):
                ch.mana_current -= 5
            victim.message(victim.t("commands.misc.telepathy.other", sender=seen_as(victim, ch), message=message))
            if "echo" in _prefs(ch):
                ch.message(t("commands.misc.telepathy.player", target=victim.name, message=message))


@command("run")
def run(character: Creature, *words: str) -> None:
    """Corre in una direzione finché si può: costa un punto di movimento per stanza.
    usage: run <direzione>
    """

    ch = character
    t = ch.t
    names = {"north": "north", "east": "east", "south": "south", "west": "west", "up": "up", "down": "down"}
    word = words[0].lower() if words else ""
    direction = next((n for n in names if n.startswith(word)), None) if word else None
    if not words:
        ch.message(t("commands.misc.run.which"))
    elif direction is None:
        ch.message(t("commands.misc.run.invalid"))
    elif ch.move_current <= 20:
        ch.message(t("commands.misc.run.too_tired"))
    elif ch.is_affected("CHARM") and ch.following is not None and ch.following.room is ch.room:
        ch.qrm(to_me="commands.misc.run.charmed", to_room="commands.misc.run.charmed_room", params={"master": ch.following.name})
    else:

        exit_ = ch.room.exits.get(Direction[direction.upper()])
        if exit_ is None or exit_.target_room is None or (exit_.door_flag != DoorFlag.NONE and not exit_.is_open):
            ch.message(t("commands.misc.run.blocked"))
            return
        ch.qrm(to_me="commands.misc.run.start", to_room="commands.misc.run.start_room")
        ch.running = True  # type: ignore[attr-defined]  # niente `look` a ogni stanza: solo l'ultima
        try:
            while ch.move_current > 20 and not ch.fighting:
                before = ch.room
                move(ch, direction)
                exit_ = ch.room.exits.get(Direction[direction.upper()])
                if ch.room is before or exit_ is None or exit_.target_room is None or exit_.target_room.zone is not ch.room.zone:
                    break
                if exit_.door_flag != DoorFlag.NONE and not exit_.is_open:
                    break
                ch.move_current -= 1
        finally:
            ch.running = False  # type: ignore[attr-defined]
        if ch.player:
            ch.player.show_room()
        tired = "tired" if ch.move_current <= 25 else "stop"
        ch.qrm(to_me=f"commands.misc.run.{tired}", to_room=f"commands.misc.run.{tired}_room")


@command("resize")
def resize(character: Character, *words: str) -> None:
    """Imposta l'altezza dello schermo (da 7 a 50 righe).
    usage: resize <righe>
    """
    rows = int(words[0]) if words and is_uint(words[0]) else 0
    if rows < 7:
        character.message(character.t("commands.misc.resize.low"))
    elif rows > 50:
        character.message(character.t("commands.misc.resize.high"))
    else:
        character.screen_rows = rows  # type: ignore[attr-defined]
        character.message(character.t("commands.misc.resize.ok"))


def _show_settings(character: Character) -> None:
    """`imposto` senza argomenti: lo stato di ogni impostazione."""
    t = character.t
    lines = [t("commands.misc.set.header")]
    lines += [t("commands.misc.set.row", name=n, value=t(f"commands.misc.set.{'yes' if settings.is_on(character, n) else 'no'}")) for n in settings.FLAGS]
    percent = settings.flee_percent(character)
    lines.append(t("commands.misc.set.row", name="fuga", value=f"{percent}%" if percent else t("commands.misc.set.no")))
    character.tell(*lines)


def _set_setting(character: Character, name: str, args: tuple[str, ...]) -> None:
    """`imposto <nome> si|no` per i toggle e `imposto fuga <percentuale>` (0 disattiva); senza valore mostra lo stato attuale."""
    t = character.t
    value = args[0].lower() if args else ""
    if name == "fuga":
        if not value:
            percent = settings.flee_percent(character)
            character.message(t("commands.misc.set.flee_show", percent=percent) if percent else t("commands.misc.set.flee_off"))
        elif not is_uint(value) or int(value) > 100:
            character.message(t("commands.misc.set.flee_range"))
        else:
            settings.set_flee_percent(character, int(value))
            character.message(t("commands.misc.set.flee_set", percent=int(value)) if int(value) else t("commands.misc.set.flee_off"))
    elif not value:
        character.message(t("commands.misc.set.value", name=name, value=t(f"commands.misc.set.{'yes' if settings.is_on(character, name) else 'no'}")))
    elif value in settings.YES or value in settings.NO:
        settings.set_on(character, name, value in settings.YES)
        character.message(t("commands.misc.set.value", name=name, value=t(f"commands.misc.set.{'yes' if value in settings.YES else 'no'}")))
    else:
        character.message(t("commands.misc.set.to_what"))


@command("set")
def set_cmd(character: Character, *words: str) -> None:
    """Impostazioni del giocatore: `set pkill enable`, `set group name <nome>`.
    usage: set <cosa> <valore>
    """
    t = character.t
    name = words[0].lower() if words else ""
    if not words:
        _show_settings(character)
    elif name in settings.FLAGS or name == "fuga":
        _set_setting(character, name, words[1:])
    elif words[0].lower() == "pkill" and len(words) == 1:
        character.tell(t("commands.misc.set.pkill_usage"), t("commands.misc.set.pkill_read"))
    elif len(words) == 1:
        character.message(t("commands.misc.set.to_what"))
    elif words[0].lower() == "pkill":
        key = "pkill_gods" if max_level(character) >= RACE_WAR_MIN_LEVEL and words[1].lower() in ("enable", "on") else "pkill_read"
        character.message(t(f"commands.misc.set.{key}"))
    elif words[0].lower() == "group" and words[1].lower() == "name":
        COMMANDS["gname"](character, *words[2:])
    else:
        character.message(t("commands.misc.set.unknown"))


RACE_WAR_MIN_LEVEL = 11
"""Livello minimo per `set pkill`."""


@command("guard")
def guard(character: Creature, *words: str) -> None:
    """Solo per i mob: un seguace fa la guardia al padrone (`guard`, `guard on`, `guard off`); un giocatore non puo'."""

    if not character.is_mob:
        character.message(character.t("commands.misc.guard.player"))
        return
    on = has(character, "GUARDIAN")
    want = not on if not words else words[0].lower() == "on"
    if want == on or (words and words[0].lower() not in ("on", "off")):
        return
    master = character.following
    if want:
        character.flags.append("GUARDIAN")  # type: ignore[attr-defined]
        if master is not None:
            character.qrm(to_me=None, to_target=(master, "commands.misc.guard.on_master"), to_room="commands.misc.guard.on_room")
    else:
        character.flags[:] = [f for f in character.flags if f.upper().replace("-", "_") not in ("GUARDIAN", "GUARDING")]  # type: ignore[attr-defined]
        character.room.echo("commands.misc.guard.off_room", exclude=[character], actor=character, player=character.name)


@command("brew")
def brew(character: Creature, *_: str) -> None:
    """Non ancora implementato."""
    character.message(character.t("commands.misc.brew.message"))


@command("vis")
def vis(character: Creature, *_: str) -> None:
    """Torna visibile: toglie l'invisibilità."""
    character.affects.pop("INVISIBLE", None)
    character.affect_mods.pop("INVISIBLE", None)
