"""Il motore dei trigger: sceglie quelli che scattano e fa eseguire le azioni (con i limiti anti-loop)."""

from __future__ import annotations

import logging
import operator
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from random import choice, randint
from typing import TYPE_CHECKING, Any

from pachimud.config.schema.pachimud import TriggersConfig
from pachimud.common.helpers.numbers import is_uint
from pachimud.trigger import functions, registry
from pachimud.trigger.schema import MOB_ONLY_MP, MP_VERBS, ROOM_VERBS, VAR_REF, Action, Condition, IfBlock
from pachimud.config.balance import balance
from pachimud import spec

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.mob.mob import Mob
    from pachimud.object.object import Object
    from pachimud.trigger.schema import Trigger

log = logging.getLogger(__name__)

_depth = 0
_budget: dict[tuple[int, str], int] = {}
"""Azioni eseguite in questo giro per (possessore, tipo di evento): un NPC chiacchierone non toglie nulla agli altri."""
_active: set[int] = set()
"""I possessori che stanno eseguendo azioni: un `act` non fa riscattare chi lo ha causato."""
_VAR = re.compile(r"\$(.)")
_SAYS = frozenset({"speech", "tell", "act", "listen"})
_FIRST_ONLY = frozenset({"bribe", "fight", "hitprcnt", "init", "reset"})
"""Come in MUDProg, di questi scatta solo il primo trigger che si verifica."""
CMP = re.compile(r"\s*(==|!=|<=|>=|<|>)?\s*(-?\d+)\s*")
"""Un confronto numerico di una condizione: `10`, `>= 10`, `!= 3`."""
_OPS = {"==": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}


@dataclass(slots=True)
class Ctx:
    """Cosa e' successo: chi possiede il trigger, chi l'ha causato, il testo, l'oggetto e la stanza."""

    owner: Any
    actor: Creature | None
    text: str
    item: Object | None
    room: Any
    srv: Any = None
    victim: Any = None
    """Il personaggio secondario dell'evento (l'avversario nei combattimenti): `$T`, `$z`."""
    item2: Any = None
    """L'oggetto secondario (il contenitore di `put`): `$p`, `$P`."""
    holder: Any = None
    """Chi porta l'oggetto che ha il trigger (`$c`, `$w`)."""
    consumed: list[bool] | None = None
    """Dove `block` e `block: true` segnano che l'azione in corso va annullata."""
    kind: str = ""
    """Il tipo di evento che ha fatto scattare il trigger."""


def settings(srv: Any) -> TriggersConfig:
    """La sezione `triggers:` della configurazione (quella di default se il server non ne ha una, come nei test)."""
    cfg = getattr(getattr(srv, "cfg", None), "triggers", None)
    return cfg if isinstance(cfg, TriggersConfig) else TriggersConfig()


_delayed: list[tuple[float, str, "Ctx"]] = []
"""I comandi di `mpdelay` in attesa: (quando, azione da espandere, contesto). Solo in memoria: si perdono col riavvio."""


def schedule(line: str, seconds: int, ctx: "Ctx") -> bool:
    """Mette in attesa `line` (un'azione, espansa quando scatta) per `seconds` secondi (`mpdelay`); falso se il possessore ne ha gia' troppi."""
    cfg = settings(ctx.srv)
    if sum(1 for _, _, c in _delayed if c.owner is ctx.owner) >= cfg.max_delayed:
        log.warning("trigger: troppi comandi in attesa per %s, '%s' scartato", _name(ctx.owner), line)
        return False
    _delayed.append((time.monotonic() + min(seconds, cfg.max_delay_seconds), line, replace(ctx, consumed=None)))
    return True


def run_delayed(srv: Any) -> None:
    """Esegue i comandi di `mpdelay` scaduti (a ogni giro dei mob: l'attesa ha quella granularita'); li scarta se il mob non c'e' piu'."""
    if not _delayed:
        return
    now = time.monotonic()
    due = [entry for entry in _delayed if entry[0] <= now]
    _delayed[:] = [entry for entry in _delayed if entry[0] > now]
    for _, line, ctx in due:
        owner = ctx.owner
        if hasattr(owner, "is_mob") and (owner.is_dead or getattr(owner, "room", None) is None or owner.instance_id not in srv.mob_manager.mobs):
            continue
        if settings(srv).enabled:
            _do(line, ctx)


def new_pulse() -> None:
    """Azzera il conteggio delle azioni dei trigger (a ogni giro dei mob)."""
    _budget.clear()


def triggers_of(owner: Any) -> list[Trigger]:
    """I trigger di un mob o di una stanza (`triggers`) o di un oggetto (gli `scripts` del suo prototipo)."""
    found = getattr(owner, "triggers", None)
    return list(found if found is not None else getattr(getattr(owner, "proto", None), "scripts", ()))


def matches(trigger: Trigger, text: str = "", item: Object | None = None) -> bool:
    """`argument` del trigger compatibile con quanto e' successo: parole (o frase con `p`) dette, oggetto dato, monete date."""
    arg = trigger.argument.strip().lower()
    if not arg:
        return True
    if trigger.type in _SAYS:
        said = text.lower()
        if arg.startswith("p "):
            return arg[2:].strip() in said
        words = set(re.findall(r"\w+", said))
        return any(w in words for w in arg.split())
    if trigger.type == "give" and item is not None:
        return arg == str(item.vnum) or any(k.startswith(arg) for k in item.keywords.lower().split())
    if trigger.type == "command":
        return text.split()[:1] != [] and text.split()[0] in arg.split()
    if trigger.type == "bribe":
        return is_uint(text) and int(text) >= int(arg)
    if trigger.type == "hour":
        return arg == "-1" or (is_uint(text) and int(arg) % 24 == int(text))
    if trigger.type in ("ocommand", "rcommand"):
        mode, _, wanted = arg.partition(" ")
        line = text.lower().strip()
        return line.startswith(wanted.strip()) if mode == "i" else wanted.strip() in line
    if trigger.type == "open":
        return any(w in set(re.findall(r"\w+", text.lower())) for w in arg.split())
    return True


def _name(thing: Any) -> str:
    return getattr(thing, "name", None) or getattr(thing, "short_description", "") or ""




def state_vars(owner: Any) -> dict[str, str]:
    """Le variabili di stato di mob, stanza o oggetto (`mpset`): in memoria, si perdono al riavvio e alla ricarica della zona."""
    found = getattr(owner, "trigger_vars", None)
    if found is None:
        found = {}
        try:
            owner.trigger_vars = found
        except AttributeError:  # un possessore senza il campo non ricorda nulla
            pass
    return found


def set_var(owner: Any, name: str, value: str | None) -> None:
    """Imposta (o, con `None`, toglie) una variabile di stato; i limiti `limits.trigger_vars_max` e `limits.trigger_value_max` tengono la memoria sotto controllo."""
    store = state_vars(owner)
    if value is None:
        store.pop(name, None)
    elif name in store or len(store) < balance.limits.trigger_vars_max:
        store[name] = value[:balance.limits.trigger_value_max]
    else:
        log.warning("trigger: troppe variabili di stato su %s, '%s' scartata", _name(owner), name)


def _random_in_room(mob: Any, room: Any, players_only: bool) -> Any:
    """Un personaggio a caso nella stanza (`$r`: mai un mob; `$R`: anche un mob), mai chi ha il trigger; un mob vede solo chi puo' vedere."""
    from pachimud.zone.room.room import can_see  # in funzione: rompe un ciclo di import

    pool = [c for c in getattr(room, "characters_present", ()) if c is not mob and not (players_only and c.is_mob)
            and (not hasattr(mob, "is_mob") or can_see(mob, c))]
    return choice(pool) if pool else None


CREATURE_VARS = "nNDiIrRlLfFtTwWcCzZ"
"""Le variabili che indicano un personaggio (le maiuscole ne danno la descrizione corta)."""


def _first(who: Any) -> str:
    return who.name.split()[0] if who is not None and who.name else ""


def leader_of(who: Any) -> Any:
    """Il capogruppo di `who` (se stesso se non e' in un gruppo)."""
    return who.following if who is not None and getattr(who, "following", None) is not None and getattr(who, "grouped", False) else who


def _holds(ctx: "Ctx", equipped: bool) -> Any:
    """Chi porta l'oggetto del trigger: addosso (`equipped`) o in inventario."""
    holder, item = ctx.holder, ctx.item
    if holder is None or item is None:
        return None
    return holder if (item in getattr(holder, "equipped", {}).values()) == equipped else None


def creature_var(key: str, ctx: "Ctx", picked: dict[str, Any] | None = None) -> Any:
    """Il personaggio a cui si riferisce la variabile `$key` (None se non c'e'); `$r`/`$R` si scelgono una volta sola per azione (`picked`)."""
    k = key.lower()
    owner = ctx.owner
    room = getattr(owner, "room", None) if hasattr(owner, "is_mob") else ctx.room
    if k == "n" or key == "D":
        return ctx.actor
    if k == "i":
        return owner if hasattr(owner, "is_mob") else None
    if k == "r":
        picked = picked if picked is not None else {}
        if key not in picked:
            picked[key] = _random_in_room(owner, room, key == "r")
        return picked[key]
    if k == "l":
        return leader_of(ctx.actor)
    if k == "f":
        return getattr(owner, "following", None)
    if k == "t":
        return ctx.victim
    if k in "wc":
        return _holds(ctx, k == "w")
    if k == "z":
        return getattr(ctx.holder, "fighting", None) or ctx.victim
    return None


def expand(action: str, mob: Any, actor: Creature | None, text: str, item: Object | None, room: Any = None, ctx: "Ctx | None" = None,
           picked: dict[str, Any] | None = None) -> str:
    """Sostituisce `${nome}` (variabile di stato di `mob`) e le variabili `$...` (`VARIABLES`; quelle senza valore sono vuote)."""
    if "${" in action:
        store = state_vars(mob)
        action = VAR_REF.sub(lambda m: store.get(m.group(0)[2:-1], ""), action)
    here = room or getattr(mob, "room", None)
    ctx = ctx or Ctx(mob, actor, text, item, here, None)
    picked = picked if picked is not None else {}
    item2 = ctx.item2
    values = {"i": _name(mob), "I": _name(mob), "t": text, "o": item.short_description if item else "", "$": "$",
              "O": item.short_description if item else "", "p": (item2.keywords.split() or [""])[0] if item2 else "",
              "P": item2.short_description if item2 else "", "@": str(getattr(here, "vnum", "")),
              "#": str(getattr(item, "instance_id", "")) if item else ""}

    def one(m: re.Match[str]) -> str:
        key = m.group(1)
        if key in values:
            return values[key]
        if key not in CREATURE_VARS:
            return m.group(0)
        who = creature_var(key, ctx, picked)
        if who is None:
            return ""
        if key in "nrlfwcz":
            return _first(who)
        return who.name if key == "N" and not who.is_mob else _name(who)

    return _VAR.sub(one, action)


STR_CMP = re.compile(r"\s*(==|!=|!/|/)?\s*(.*?)\s*", re.DOTALL)
"""Un confronto di testo: `Gino`, `== Gino`, `!= Gino`, `/ gin` (contiene), `!/ gin` (non contiene)."""


def is_contains_op(expr: str) -> bool:
    """`expr` comincia con l'operatore `/` o `!/`."""
    return bool((m := STR_CMP.fullmatch(expr)) and m[1] in ("/", "!/"))


def str_compare(expr: str, value: str) -> bool:
    """`value` rispetto a `expr` (testo uguale, o `/`, `!/`, `!=` come in `STR_CMP`), senza distinguere le maiuscole."""
    m = STR_CMP.fullmatch(str(expr))
    assert m is not None
    op, want, have = m[1] or "==", m[2].lower(), value.lower()
    return {"==": have == want, "!=": have != want, "/": want in have, "!/": want not in have}[op]


def compare(expr: int | str, value: int) -> bool:
    """`value` rispetto a `expr` (un numero, o un confronto come `">= 10"`)."""
    m = CMP.fullmatch(str(expr))
    return bool(m) and _OPS[m[1] or "=="](value, int(m[2]))


def _var_ok(cond: Condition, owner: Any) -> bool:
    """`var`: ogni variabile di stato di `owner` e' uguale al valore o soddisfa il confronto (`">= 3"`)."""
    return vars_match(cond.var, state_vars(owner))


def vars_match(wanted: dict[str, str] | None, store: dict[str, str]) -> bool:
    """Ogni variabile di `wanted` (nome -> valore, confronto numerico o di testo) regge nel `store`; una assente vale vuota."""
    for name, want in (wanted or {}).items():
        have = store.get(name, "")
        if is_contains_op(want):
            if not str_compare(want, have):
                return False
            continue
        numeric = CMP.fullmatch(want) and re.fullmatch(r"-?\d+", have)
        if have != want and not (numeric and compare(want, int(have))):
            return False
    return True


def _carries(who: Creature, key: str) -> bool:
    """Ha addosso (inventario o equipaggiamento) un oggetto col vnum o la parola chiave `key`."""
    key = key.lower()
    items = [*getattr(who, "inventory", ()), *getattr(who, "equipped", {}).values()]
    return any(key == str(o.vnum) or any(k.startswith(key) for k in o.keywords.lower().split()) for o in items)


def _time_ok(cond: Condition, ctx: Ctx) -> bool:
    """`time` (ora del mondo) e `is_night` (prima dell'alba o dopo il tramonto); senza meteo sono falsi."""
    weather = getattr(ctx.srv, "weather", None)
    if weather is None:
        return False
    night = weather.hour < weather.sun_rise or weather.hour >= weather.sun_set
    return (cond.time is None or compare(cond.time, weather.hour)) and (cond.is_night is None or cond.is_night == night)


def _is_present(name: str, ctx: Ctx) -> bool:
    """`ispresent`: c'e' nel mondo un giocatore o mob con quel nome (parole unite da `-`, nell'ordine) che chi ha il trigger vede."""
    from pachimud.zone.room.room import can_see  # in funzione: rompe un ciclo di import

    parts = name.lower().split("-")
    srv = ctx.srv
    found = [*getattr(getattr(srv, "mob_manager", None), "mobs", {}).values(), *(p.character for p in getattr(srv, "pcs", {}).values() if getattr(p, "character", None))]
    for c in found:
        words = [*str(getattr(c, "keywords", "")).lower().split(), *str(getattr(c, "name", "")).lower().split()]
        if not all(any(w.startswith(part) for w in words) for part in parts):
            continue
        if not hasattr(ctx.owner, "is_mob") or can_see(ctx.owner, c):
            return True
    return False


def _owner_checks(cond: Condition, ctx: Ctx) -> bool:
    """Le verifiche che mettono a confronto chi ha il trigger e `$n` (non guardano `who`): `sameroom`, `cansee`, `ispresent`."""
    from pachimud.zone.room.room import can_see  # in funzione: rompe un ciclo di import

    actor = ctx.actor
    if cond.sameroom is not None:
        here = getattr(ctx.owner, "room", None) if hasattr(ctx.owner, "is_mob") else ctx.room
        if cond.sameroom != (actor is not None and here is not None and getattr(actor, "room", None) is here):
            return False
    if cond.cansee is not None:
        sees = actor is not None and (not hasattr(ctx.owner, "is_mob") or can_see(ctx.owner, actor))
        if cond.cansee != sees:
            return False
    if cond.text is not None and not str_compare(cond.text, ctx.text):
        return False
    return cond.ispresent is None or _is_present(cond.ispresent, ctx)


def _alignment(who: Creature) -> str:
    """`good` (350 o piu'), `evil` (-350 o meno), altrimenti `neutral`."""
    return "good" if who.alignment >= 350 else "evil" if who.alignment <= -350 else "neutral"


_WHO_TESTS: dict[str, Callable[[Any, Any], bool]] = {
    "level": lambda v, who: compare(v, who.level),
    "hp": lambda v, who: compare(v, who.hit_points_current * 100 // max(1, who.hit_points_max)),
    "sex": lambda v, who: who.gender == v,
    "race": lambda v, who: (who.race_id or "").lower() == v.lower(),
    "class_": lambda v, who: v.lower() in {c.lower() for c in (*who.levels, who.class_id or "")},
    "carries": lambda v, who: _carries(who, v),
    "is_player": lambda v, who: v == (not who.is_mob),
    "is_fighting": lambda v, who: v == (getattr(who, "fighting", None) is not None),
    "has_effect": lambda v, who: who.is_affected(v.upper()),
    "vnum": lambda v, who: bool(who.is_mob) and compare(v, getattr(who, "vnum", -1)),
    "isimmort": lambda v, who: v == _above_mortal(who),
    "inroom": lambda v, who: compare(v, getattr(getattr(who, "room", None), "vnum", -1)),
    "position": lambda v, who: compare(v, int(who.position)),
    "alignment": lambda v, who: v == _alignment(who),
    "gold": lambda v, who: compare(v, getattr(who, "gold", 0)),
    "mana": lambda v, who: compare(v, who.mana_current),
    "move": lambda v, who: compare(v, who.move_current),
    "hit_points": lambda v, who: compare(v, who.hit_points_current),
    "name": lambda v, who: str_compare(v, who.name or ""),
}
"""Le verifiche della condizione su chi (`who`): chiave della condizione -> (valore, creatura) -> vero se regge."""


def _above_mortal(who: Creature) -> bool:
    """`who` ha un livello da immortale (oltre `balance.levels.max_mortal`)."""
    from pachimud.character.saving import max_level

    return max_level(who) > balance.levels.max_mortal


def _basic_checks(cond: Condition, ctx: Ctx) -> bool:
    """Le verifiche che non riguardano chi (caso, orario, variabili, possessore, `or`)."""
    if cond.model_extra and not registry.check_extra(cond.model_extra, ctx, ctx.actor if cond.who == "n" else ctx.owner):
        return False
    if cond.chance is not None and randint(1, 100) > cond.chance:
        return False
    if (cond.time is not None or cond.is_night is not None) and not _time_ok(cond, ctx):
        return False
    if cond.var is not None and not _var_ok(cond, ctx.owner):
        return False
    return _owner_checks(cond, ctx) and (cond.or_ is None or any(check(c, ctx) for c in cond.or_))


def _anyone(cond: Condition, ctx: Ctx) -> Creature | None:
    """Il primo giocatore nella stanza per cui regge una condizione `who: any` (un mob guarda solo chi vede; mai chi ha `nohassle`)."""
    from pachimud.character.saving import no_hassle  # in funzione: rompe un ciclo di import
    from pachimud.zone.room.room import can_see  # in funzione: rompe un ciclo di import

    owner = ctx.owner
    room = owner.room if hasattr(owner, "is_mob") else ctx.room
    as_actor = cond.model_copy(update={"who": "n"})
    for c in list(getattr(room, "characters_present", ())):
        if c.is_mob or no_hassle(c) or (hasattr(owner, "is_mob") and not can_see(owner, c)):
            continue
        if check(as_actor, replace(ctx, actor=c)):
            return c
    return None


def check(cond: Condition, ctx: Ctx) -> bool:
    """Tutte le verifiche della condizione sono vere (le chiavi sconosciute le segnala `validate`: qui sono false)."""
    if cond.who == "any":
        return _anyone(cond, ctx) is not None
    if not _basic_checks(cond, ctx) or not functions.world_checks(cond, ctx):
        return False
    who = ctx.actor if cond.who == "n" else ctx.owner
    tests = [(k, getattr(cond, k)) for k in _WHO_TESTS if getattr(cond, k) is not None]
    if not tests and not any(getattr(cond, k) is not None for k in functions.WHO_KEYS):
        return True
    if who is None or not hasattr(who, "is_mob"):
        return False
    return all(_WHO_TESTS[k](v, who) for k, v in tests) and all(functions.who_checks(cond, who, ctx))


def _echo(verb: str, line: str, ctx: Ctx, target: Any = None) -> None:
    """`mpecho*`: manda il testo alla stanza (`mpecho`), a `target` (`mpechoat`, di default `$n`), a tutti tranne `target`
    (`mpechoaround`), a tutta la zona, al mondo, al mondo fuori dalla zona o alla stanza e a quelle vicine (`mpasound`).
    `target` e' un personaggio o una lista (`gruppo`)."""
    text = line.split(None, 1)[1] if " " in line.strip() else ""
    room = ctx.owner.room if hasattr(ctx.owner, "is_mob") else ctx.room  # un mob che si e' spostato (mpgoto) parla dove si trova
    if verb in WIDE_ECHOES:
        text = text[:1].upper() + text[1:]
        for r in _wide_rooms(verb, room, ctx):
            for c in list(getattr(r, "characters_present", ())):
                c.message(text)
        return
    who = target if target is not None else ctx.actor
    group = who if isinstance(who, list) else [who]
    for c in list(getattr(room, "characters_present", ())):
        if verb == "mpecho" or (verb == "mpechoat") == (c in group):
            c.message(text)


WIDE_ECHOES = ("mpechozone", "mpechoworld", "mpechoworldnozone", "mpasound")


def _wide_rooms(verb: str, room: Any, ctx: Ctx) -> list[Any]:
    """Le stanze che sentono un `mpechozone` (la zona di `room`), `mpechoworld` (tutte), `mpechoworldnozone` (tutte fuori dalla zona) o `mpasound` (questa e le vicine)."""
    zone = getattr(room, "zone", None)
    if verb == "mpasound":
        return [room, *(e.target_room for e in room.exits.values() if e.target_room is not None)]
    if verb == "mpechozone":
        return list(zone.rooms.values()) if zone is not None else [room]
    everything = list(getattr(getattr(ctx.srv, "zone_manager", None), "rooms", {}).values())
    return everything if verb == "mpechoworld" else [r for r in everything if getattr(r, "zone", None) is not zone]


def _echo_target(action: str, ctx: Ctx, picked: dict[str, Any]) -> tuple[str, Any]:
    """`mpechoat|mpechoaround <$x|gruppo $x> testo`: toglie il bersaglio (una variabile personaggio, anche `gruppo $x`) e lo ritorna;
    senza bersaglio vale `$n`."""
    from pachimud.fight.combat import group_members  # in funzione: rompe un ciclo di import

    verb, _, rest = action.partition(" ")
    words = rest.split(None, 2)
    group = len(words) > 1 and words[0].lower() in ("gruppo", "group") and words[1][:1] == "$"
    ref = words[1] if group else words[0] if words else ""
    if not (len(ref) == 2 and ref[0] == "$" and ref[1] in CREATURE_VARS) or (verb == "mpechoaround" and ref == "$n" and not group):
        return action, None  # `mpechoaround $n testo` resta com'era: `$n` fa parte del testo e si esclude chi ha causato l'evento
    who = creature_var(ref[1], ctx, picked)
    remaining = (words[2] if len(words) > 2 else "") if group else (rest.split(None, 1)[1] if len(words) > 1 else "")
    members: Any = group_members(who) if group and who is not None else who
    return f"{verb} {remaining}", members if members is not None else []


def _do(action: str, ctx: Ctx) -> bool:
    """Un'azione: variabili espanse, poi eseguita. Ritorna falso se il mob non c'e' piu' (`mppurge self`)."""
    room = getattr(ctx.owner, "room", None) if hasattr(ctx.owner, "is_mob") else ctx.room
    picked: dict[str, Any] = {}
    target = None
    if action.split(None, 1)[:1] == ["mpdelay"]:
        return _delay(action, ctx, room)
    if action.split(None, 1)[:1] in (["mpechoat"], ["mpechoaround"]):  # sintassi MUDProg `mpechoat <bersaglio> testo`
        action, target = _echo_target(action, ctx, picked)
    return execute(expand(action, ctx.owner, ctx.actor, ctx.text, ctx.item, room, ctx, picked), ctx, target)


def _delay(action: str, ctx: Ctx, room: Any) -> bool:
    """`mpdelay <secondi> <azione>`: l'azione resta com'e' (le variabili si espandono quando scatta) e va in attesa."""
    _, _, rest = action.partition(" ")
    seconds, _, line = rest.strip().partition(" ")
    seconds = expand(seconds, ctx.owner, ctx.actor, ctx.text, ctx.item, room, ctx)
    if not seconds.isdecimal() or int(seconds) < 1 or not line.strip():
        log.warning("trigger: %r non eseguibile per %s: uso: mpdelay <secondi> <azione>", action, _name(ctx.owner))
        return True
    schedule(line.strip(), int(seconds), ctx)
    return True


def execute(line: str, ctx: Ctx, target: Any = None) -> bool:
    """Esegue una riga gia' espansa: un `mpecho*` (a `target` se c'e'), un comando MP (solo mob) o un comando del mob."""
    from pachimud.command.registry import execute_command  # in funzione: rompe un ciclo di import

    if not line.split():
        return True
    name, *args = line.split()
    try:
        if name in ROOM_VERBS:
            _echo(name, line, ctx, target)
        elif name in registry.ACTIONS:
            return registry.ACTIONS[name](args, ctx) is not False
        elif name in MP_VERBS and (hasattr(ctx.owner, "is_mob") or name not in MOB_ONLY_MP):
            from pachimud.trigger import mpcommands  # in funzione: rompe un ciclo di import

            return mpcommands.run(name, args, ctx, settings(ctx.srv).max_spawned)
        elif hasattr(ctx.owner, "is_mob"):
            execute_command(ctx.owner, name, *args)
        else:
            log.warning("trigger: %r non e' un'azione valida per %s", line, _name(ctx.owner))
    except Exception:
        log.exception("trigger: azione %r fallita per %s", line, _name(ctx.owner))
    return True


def _run(actions: list[Action], ctx: Ctx, cfg: TriggersConfig) -> bool:
    """Esegue le azioni (con gli `if`); ritorna falso se il limite di azioni per giro le ha fermate."""
    key = (id(ctx.owner), ctx.kind)
    for action in actions:
        if isinstance(action, IfBlock):
            if action.if_.who == "any":
                found = _anyone(action.if_, ctx)
                branch, inner = (action.then, replace(ctx, actor=found)) if found is not None else (action.else_, ctx)
            else:
                branch, inner = action.then if check(action.if_, ctx) else action.else_, ctx
            if not _run(branch, inner, cfg):
                return False
            continue
        if _budget.get(key, 0) >= cfg.max_actions_per_pulse:
            log.warning("trigger: limite di azioni per giro raggiunto (%s)", _name(ctx.owner))
            return False
        _budget[key] = _budget.get(key, 0) + 1
        if not _do(action, ctx):
            return False
    return True


def _find_srv(owner: Any, actor: Any, room: Any) -> Any:
    """Il server: da chi possiede il trigger, da chi l'ha causato o dal gestore delle zone della stanza."""
    return getattr(owner, "srv", None) or getattr(actor, "srv", None) or getattr(getattr(room, "manager", None), "srv", None)


def _due(trigger: Trigger, idx: int, owner: Any, text: str, item: Object | None, done: set[int] | None, ran: set[bool]) -> bool:
    """Il trigger `idx` di `owner` scatta ora: il testo combacia, tira la sua probabilita' e, per `hitprcnt`, i punti ferita sono
    scesi sotto la soglia e non e' gia' scattato in questo combattimento (`done`). Dei tipi `_FIRST_ONLY` scatta uno solo fra i trigger
    del possessore e uno solo fra quelli della sua spec (`ran`: chi dei due e' gia' scattato)."""
    if trigger.type in _FIRST_ONLY and trigger.from_spec in ran:
        return False
    if not matches(trigger, text, item) or randint(1, 100) > trigger.chance:
        return False
    if trigger.type == "hitprcnt":
        if done is None or idx in done or owner.hit_points_current * 100 // max(1, owner.hit_points_max) >= int(trigger.argument):
            return False
        done.add(idx)  # una volta per combattimento: lo azzera il giro dei mob quando non combatte piu'
    return True


def fire(owner: Any, type_: str, actor: Creature | None = None, text: str = "", item: Object | None = None, room: Any = None,
         srv: Any = None, consumed: list[bool] | None = None, victim: Any = None, item2: Any = None, holder: Any = None) -> bool:
    """Fa scattare i trigger di tipo `type_` di `owner` (mob, oggetto o stanza); ritorna se ne e' scattato almeno uno.
    `consumed` raccoglie un `True` per ogni trigger scattato con `block: true` (il comando `command` non va eseguito).

    Limiti anti-loop (`triggers:`): profondita' massima di trigger dentro trigger (un `say` che ne fa scattare un altro) e numero
    massimo di azioni tra un giro dei mob e l'altro, per possessore e tipo di evento."""
    global _depth

    all_triggers = triggers_of(owner)
    room = room or getattr(owner, "room", None)
    srv = srv or _find_srv(owner, actor, room)
    cfg = settings(srv)
    if not any(t.type == type_ for t in all_triggers) or not cfg.enabled or _depth >= cfg.max_depth:
        return False
    if type_ == "act" and id(owner) in _active:
        return False
    ctx = Ctx(owner, actor, text, item, room, srv, victim, item2, holder, consumed, type_)
    done: set[int] | None = getattr(owner, "fired_triggers", None)
    fired = False
    ran: set[bool] = set()
    _depth += 1
    _active.add(id(owner))
    try:
        for idx, trigger in enumerate(all_triggers):
            if trigger.type != type_ or not _due(trigger, idx, owner, text, item, done, ran):
                continue
            fired = True
            if consumed is not None and trigger.block:
                consumed.append(True)
            ran.add(trigger.from_spec)
            if not _run(trigger.actions, ctx, cfg):
                break
    finally:
        _depth -= 1
        _active.discard(id(owner))
    if fired and type_ in ("listen", "speech", "tell") and getattr(owner, "is_mob", False) and actor is not None:
        _gmcp_event(owner, actor, type_)
    return fired


def _gmcp_event(mob: Any, actor: Creature, type_: str) -> None:
    """`MP.Event` per il client grafico italiano di chi ha parlato: un mob ha reagito (`listen`/`speech` 2, `tell` 4)."""
    from pachimud.server.gmcp import italian  # in funzione: rompe un ciclo di import

    data = italian.look_event("mob", getattr(mob, "vnum", 0), getattr(mob, "short_description", "") or mob.name)
    italian.emit(actor, "MP.Event", {"evento": italian.MP_EVENTS[type_], "elemento": data["tipo"], "vnum": data["vnum"], "descr": data["descr"]})


def fight_objects(who: Creature, other: Creature, type_: str, holder: Creature) -> None:
    """I trigger `type_` (`fight`, `fightwashit`) degli oggetti addosso a `who`, nel combattimento con `other`: per `fight` chi li ha
    causati e' `who` (sta per colpire), per `fightwashit` e' `other` (l'avversario che colpisce `who`)."""
    for o in list(who.equipped.values()):
        if getattr(o.proto, "scripts", None):
            fire(o, type_, who if type_ == "fight" else other, item=o, room=who.room, victim=other, holder=holder)


def fire_block(owner: Any, type_: str, actor: Creature | None = None, text: str = "", **kw: Any) -> bool:
    """Come `fire`, ma ritorna vero se un trigger ha bloccato l'azione (`block: true` o il comando `block`)."""
    consumed: list[bool] = []
    fire(owner, type_, actor, text, consumed=consumed, **kw)
    return bool(consumed)


def _awake(mob: Mob) -> bool:
    from pachimud.mob.behavior import is_free  # in funzione: rompe un ciclo di import

    return is_free(mob)


def say(room: Any, speaker: Creature, text: str) -> None:
    """Qualcuno ha detto `text` nella stanza: i mob presenti (non chi ha parlato) possono reagire (`speech`), e la stanza."""
    for mob in list(room.characters_present):
        if mob is not speaker and mob.is_mob and _awake(mob):
            fire(mob, "speech", speaker, text)
    fire(room, "speech", speaker, text, room=room)
    listen(room, speaker, text)


def listen(room: Any, speaker: Creature, text: str) -> None:
    """`listen`: chi ascolta cio' che si dice in stanza (`dico` o `dico a`): mob, stanza e oggetti (a terra o addosso a chi c'e')."""
    for mob in list(room.characters_present):
        if mob is not speaker and mob.is_mob and _awake(mob):
            fire(mob, "listen", speaker, text)
    fire(room, "listen", speaker, text, room=room)
    for o, r in _objects_here(room, "listen", speaker):
        fire(o, "listen", speaker, text, o, r)


def _objects_here(room: Any, type_: str, actor: Any = None) -> list[tuple[Any, Any]]:
    """Gli oggetti con un trigger `type_` che stanno nella stanza: a terra, nei contenitori o addosso a chi c'e'."""
    srv = getattr(actor, "srv", None) or getattr(getattr(room, "manager", None), "srv", None)
    if srv is None or getattr(getattr(srv, "object_manager", None), "objects_protos", None) is None:
        return []
    return _each_object(srv, type_, [room], list(room.characters_present))


def greet(room: Any, who: Creature) -> None:
    """Qualcuno e' entrato nella stanza: la stanza scatta con `enter`, se e' un mob con `entry`; i mob presenti con `all_greet`
    (chiunque, anche senza vederlo) oppure, se non ne hanno, con `greet` (solo un giocatore che vedono)."""
    from pachimud.zone.room.room import can_see  # in funzione: rompe un ciclo di import

    fire(room, "enter", who, room=room)
    spec.room_event(room, "enter", who=who)
    if who.is_mob:
        fire(who, "entry", room=room)
    for mob in list(room.characters_present):
        if mob is who or not mob.is_mob or not _awake(mob):
            continue
        if not fire(mob, "all_greet", who) and not who.is_mob and can_see(mob, who):
            fire(mob, "greet", who)
    for o, r in _objects_here(room, "greet", who):
        fire(o, "greet", who, item=o, room=r)


def leave(room: Any, who: Creature) -> None:
    """`who` sta uscendo da `room`: scattano `exit` della stanza, dei mob presenti e degli oggetti che ci sono."""
    fire(room, "exit", who, room=room)
    for mob in list(room.characters_present):
        if mob is not who and mob.is_mob and _awake(mob):
            fire(mob, "exit", who)
    for o, r in _objects_here(room, "exit", who):
        fire(o, "exit", who, item=o, room=r)


def command(room: Any, actor: Creature, name: str, args: list[str], aliases: tuple[str, ...] = ()) -> bool:
    """`actor` (un giocatore o un mob) ha scritto il comando `name`: scattano i `command` dei mob presenti per quel nome (`$t` e' la riga
    intera), gli `rcommand` della stanza e gli `ocommand` degli oggetti a terra o addosso a `actor` (argomento `p|i azione bersaglio`,
    anche con un alias del comando). Vero se un trigger ha `block: true` o `block` e il comando va quindi annullato."""
    line, consumed = " ".join([name, *args]), []
    try:
        return _fire_command(room, actor, name, args, aliases, line, consumed)
    finally:
        setattr(actor, "last_cmd", name)  # `lastcmd`: dal comando dopo, e' quello appena scritto


def _fire_command(room: Any, actor: Creature, name: str, args: list[str], aliases: tuple[str, ...], line: str, consumed: list[bool]) -> bool:
    """I trigger `command`, `rcommand` e `ocommand` per il comando di `actor` (vedi `command`)."""
    for mob in list(room.characters_present):
        if mob is not actor and mob.is_mob and getattr(mob, "triggers", None) and _awake(mob):
            fire(mob, "command", actor, line, consumed=consumed)
    for alias in (name, *aliases):
        said = " ".join([alias, *args])
        fire(room, "rcommand", actor, said, room=room, consumed=consumed)
        srv = getattr(actor, "srv", None)
        if srv is not None and getattr(getattr(srv, "object_manager", None), "objects_protos", None) is not None:
            for o, r in _each_object(srv, "ocommand", [room], [actor]):
                fire(o, "ocommand", actor, said, o, r, consumed=consumed)
    return bool(consumed)


_actor: ContextVar[Creature | None] = ContextVar("act_actor", default=None)


@contextmanager
def acting(actor: Creature | None) -> Iterator[None]:
    """Per la durata del blocco i messaggi ai mob raccontano cio' che fa `actor`: e' il `$n` dei trigger `act`."""
    token = _actor.set(actor)
    try:
        yield
    finally:
        _actor.reset(token)


def act(mob: Mob, text: str) -> None:
    """Il mob ha ricevuto il messaggio `text` (una descrizione d'azione in stanza): trigger `act`."""
    if getattr(mob, "triggers", None) and _awake(mob):
        fire(mob, "act", _actor.get(), _VAR_COLOR.sub("", text))


_VAR_COLOR = re.compile(r"\{[^{}]*\}")


def _has_type(owner_triggers: Any, type_: str) -> bool:
    return any(t.type == type_ for t in owner_triggers)


_wanted: dict[str, tuple[int, int, frozenset[int]]] = {}


def _protos_with(srv: Any, type_: str) -> frozenset[int]:
    """I vnum dei prototipi con un trigger `type_` (in cache per tipo).

    shortcut: la cache vale finche' la tabella dei prototipi ha lo stesso id e la stessa lunghezza; un reload che la sostituisce con
    una di pari lunghezza ma id uguale non e' rilevato (non succede: il reload crea una tabella nuova)."""
    protos = srv.object_manager.objects_protos
    key = (id(protos), len(protos))
    hit = _wanted.get(type_)
    if hit is None or hit[:2] != key:
        hit = (*key, frozenset(v for v, p in protos.items() if _has_type(p.scripts, type_)))
        _wanted[type_] = hit
    return hit[2]


def _each_object(srv: Any, type_: str, rooms: Any, holders: Any) -> Any:
    """Gli oggetti il cui prototipo ha un trigger `type_`, con la stanza dove sono (a terra o in un contenitore delle `rooms`,
    addosso o in mano a uno degli `holders`). Non crea nulla se nessun prototipo ne ha uno."""
    wanted = _protos_with(srv, type_)
    found: list[tuple[Any, Any]] = []
    if not wanted:
        return found

    def walk(items: Any, room: Any) -> None:
        for o in list(items):
            if o.vnum in wanted:
                found.append((o, room))
            walk(o.contents, room)

    for room in rooms:
        walk(room.objects_present, room)
    for who in holders:
        if who.room is not None and not who.room.is_void:
            walk([*who.inventory, *who.equipped.values()], who.room)
    return found


def world_random(srv: Any) -> None:
    """Il giro `random` di stanze e oggetti (i mob li fa `mob.behavior`): ogni stanza con un trigger `random` e ogni oggetto
    (a terra, in un contenitore, addosso o in mano a chi lo porta) il cui prototipo ne ha uno scatta con la sua `chance`.

    Costo: si guardano solo i prototipi con `random` (pochi) e il mondo si scorre senza creare nulla se non ce ne sono."""
    if not settings(srv).enabled or getattr(srv, "zone_manager", None) is None:
        return
    for room in list(srv.zone_manager.rooms.values()):
        if _has_type(room.triggers, "random"):
            fire(room, "random", room=room, srv=srv)
    holders = [*srv.mob_manager.mobs.values(), *(p.character for p in srv.pcs.values() if getattr(p, "character", None))]
    for o, room in _each_object(srv, "random", list(srv.zone_manager.rooms.values()), holders):
        fire(o, "random", item=o, room=room, srv=srv)


def zone_event(srv: Any, zone: Any, type_: str) -> None:
    """`init` (la zona si apre la prima volta) o `reset` (la zona si resetta): scattano le stanze, i mob e gli oggetti della zona.
    Come in MUDProg per ognuno scatta solo il primo trigger di quel tipo."""
    if not settings(srv).enabled:
        return
    for room in list(zone.rooms.values()):
        fire(room, type_, room=room, srv=srv)
    mobs = [m for m in list(zone.mobs.values()) if m.instance_id in srv.mob_manager.mobs and m.room is not None]
    for mob in mobs:
        fire(mob, type_, srv=srv)
    for o, room in _each_object(srv, type_, list(zone.rooms.values()), mobs):
        fire(o, type_, item=o, room=room, srv=srv)


def world_hour(srv: Any, hour: int) -> None:
    """Un'ora di gioco e' passata: scattano i trigger `hour` di mob e stanze (`text` e' l'ora, 0-23)."""
    if not settings(srv).enabled or getattr(srv, "zone_manager", None) is None:
        return
    for room in list(srv.zone_manager.rooms.values()):
        if _has_type(room.triggers, "hour"):
            fire(room, "hour", text=str(hour), room=room, srv=srv)
    for mob in list(srv.mob_manager.mobs.values()):
        if mob.room is not None and _has_type(getattr(mob, "triggers", ()), "hour"):
            fire(mob, "hour", text=str(hour), srv=srv)
