"""I comandi MP veri dei trigger (`mptransfer`, `mpgoto`, `mpat`, `mpload`, `mppurge`, `mpkill`, `mpforce`, `mpset`, `mpunset`, `mpadd`).

Oggetti e stanze li usano tranne `MOB_ONLY_MP` (e `mppurge self`): "qui" e' la stanza dove si trova l'oggetto o che ha il trigger.
Non sono comandi registrati: un giocatore non li puo' scrivere.
`parse` e' condivisa con `pachimud validate`, che controlla sintassi e vnum senza avviare il server."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING, Any, cast

from pachimud.character.creature import is_player
from pachimud.trigger.schema import MP_VERBS
from pachimud.fight.combat import group_members
from pachimud.character import equipment as eq
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.zone.room.enums import Direction
from pachimud.zone.room.room import Exit
from pachimud.character.saving import is_immortal
from pachimud.fight.combat import stop_all_fighting_with
from pachimud.command.wiz import _extract
from pachimud.trigger import engine
from random import randint
from pachimud.fight.combat import update_pos
from pachimud.fight.immunity import pre_proc_dam
from pachimud.quest import state
from pachimud.quest.registry import get_book
from pachimud.character.enums import Position
from pachimud.common.helpers.target import find_item
from pachimud.trigger.programs import get_programs

if TYPE_CHECKING:
    from pachimud.trigger.engine import Ctx

log = logging.getLogger(__name__)

Ref = tuple[str, int | str]
"""Un riferimento: (`room`|`mob`|`object`, vnum) oppure (`quest`, id della quest)."""
QUEST_ACTIONS = ("give", "advance", "complete", "fail")
"""I sotto-comandi di `mpquest`."""
USAGE = {
    "mptransfer": "mptransfer <chi|all|tutti|group|gruppo [<chi>]> <vnum stanza>",
    "mpgoto": "mpgoto <vnum stanza>",
    "mpat": "mpat <vnum stanza> <comando>",
    "mpload": "mpload mob <vnum> | mpload obj <vnum> [inv]",
    "mppurge": "mppurge [self|chi|oggetto]",
    "mpkill": "mpkill <chi>",
    "mpforce": "mpforce <mob|tutti|gruppo <chi>> <comando>",
    "mpset": "mpset <nome> <valore>",
    "mpunset": "mpunset <nome>",
    "mpadd": "mpadd <nome> <numero>",
    "mpdamage": "mpdamage <chi|all|tutti|group|gruppo [<chi>]> <XdY> [no_scrap] [DANNO_DA_...]",
    "mpheal": "mpheal <chi|all|tutti|group|gruppo [<chi>]> <XdY>",
    "mpgiveexp": "mpgiveexp <chi> <px> [gmul|gdiv|single]",
    "mpgivemoney": "mpgivemoney <chi> <monete> [gmul|gdiv|single]",
    "mpcast": "mpcast '<magia>' [chi]",
    "block": "block <chi>",
    "mpscast": "mpscast '<magia>' [chi]",
    "mpopen": "mpopen <vnum stanza1> <vnum stanza2> <direzione 0-5>",
    "mpclose": "mpclose <vnum stanza1> <vnum stanza2>",
    "mpcommand": "mpcommand <comando>",
    "mpjunk": "mpjunk <oggetto>",
    "mpscrap": "mpscrap <oggetto>",
    "mpprendo": "mpprendo <oggetto|tutto> [contenitore|tutto]",
    "mpposo": "mpposo <oggetto|tutto>",
    "mpimpugno": "mpimpugno <oggetto>",
    "mpaggressive": "mpaggressive <mob|self> <0|1|on|off>",
    "mpposition": "mpposition <chi|self> <1-9>",
    "mpquest": "mpquest give|complete|fail <chi> <quest> | mpquest advance <chi> <quest> <obiettivo>",
    "mpsetvar": "mpsetvar <chi|all|tutti|group|gruppo> <nome> <valore>",
    "mpaddvar": "mpaddvar <chi|all|tutti|group|gruppo> <nome> <numero>",
    "mpunsetvar": "mpunsetvar <chi|all|tutti|group|gruppo> <nome>",
    "mpcall": "mpcall <id di un trigger o di un programma>",
    "mpdelay": "mpdelay <secondi> <azione>",
    "mplog": "mplog <testo>",
    "mpmovecorpse": "mpmovecorpse <chi> <vnum stanza>",
    "mpobtadvance": "mpobtadvance <chi> <contatore> [quanto]",
    "mpbreath": "mpbreath <soffio> [chi]",
    "mphelpclan": "mphelpclan",
    "mpmessage": "mpmessage <chiave per la stanza> [chiave per $n]",
}
PVAR_BASE = {"mpsetvar": "mpset", "mpaddvar": "mpadd", "mpunsetvar": "mpunset"}
"""I comandi sulle variabili persistenti di un giocatore -> il loro gemello sulle variabili di chi ha il trigger."""
MAX_OBJECTIVE_STEP = 1000
"""Quanto puo' far avanzare un contatore un solo `mpobtadvance`."""
BOOLEANS = {"1": True, "on": True, "si": True, "true": True, "0": False, "off": False, "no": False, "false": False}
"""Il valore booleano di `mpaggressive`."""
DICE = re.compile(r"(\d{1,4})d(\d{1,4})", re.IGNORECASE)
"""`XdY` di `mpdamage` e `mpheal`."""
DAMAGE_TYPES = {
    "DANNO_DA_FUOCO": "fire", "DANNO_DA_FREDDO": "cold", "DANNO_DA_ENERGIA": "energy", "DANNO_DA_ELETTRICITA": "elec", "DANNO_DA_ACIDO": "acid",
    "DANNO_DA_GAS": "poison", "DANNO_DA_BOTTA": "blunt", "DANNO_DA_TAGLIO": "slash", "DANNO_DA_PUNTA": "pierce", "DANNO_DA_RISUCCHIO": "drain",
    "DANNO_DA_VELENO": "poison", "DANNO_INDEFINITO": "",
}
"""Il tipo di danno di MUDProg -> l'`element` che conta per resistenze e immunita' (vuoto = nessuna; il gas conta come veleno)."""
SHARE_MODES = ("gmul", "gdiv", "single")
"""`mpgiveexp`/`mpgivemoney`: a tutto il gruppo senza dividere, diviso nel gruppo, solo al personaggio."""
GROUP_WORDS = {"all": "all", "tutti": "all", "group": "group", "gruppo": "group"}
"""`mptransfer all|group`: tutti nella stanza, o il gruppo di `$n`."""


GROUP_OF = "group:"
"""Prefisso interno di `GRUPPO <chi>`: il gruppo di un personaggio qualunque (non solo di `$n`)."""


def normalize(name: str, args: list[str]) -> list[str]:
    """`mpdamage|mpheal|mptransfer|mpforce GRUPPO <chi> ...` (sintassi del manuale) diventa `group:<chi> ...`; la forma
    `group ...` (il gruppo di `$n`) non cambia."""
    if len(args) > 1 and args[0].lower() in ("gruppo", "group") and name in ("mpdamage", "mpheal", "mptransfer", "mpforce"):
        rest = args[2:] if len(args) > 2 else []
        named = (name == "mpforce" and len(args) > 2) or (name in ("mpdamage", "mpheal") and not DICE.fullmatch(args[1])) \
            or (name == "mptransfer" and not args[1].isdecimal())
        if named:
            return [GROUP_OF + args[1], *rest]
    return args


Parsed = tuple[str | None, list[Ref]]
"""L'esito di un controllo di sintassi: (errore o `None`, riferimenti)."""
Parser = Callable[[str, list[str], str], Parsed]
"""Un controllo di sintassi: (verbo, argomenti, messaggio d'uso) -> esito."""


def _outcome(ok: bool, bad: str, refs: list[Ref] | None = None) -> Parsed:
    """`(None, refs)` se `ok`, altrimenti `(bad, [])`."""
    return (None, refs or []) if ok else (bad, [])


def _parse_var(name: str, args: list[str], bad: str) -> Parsed:
    """`mpset <nome> <valore>`, `mpunset <nome>`, `mpadd <nome> <numero>`."""
    n = len(args)
    if n < 1 or not re.fullmatch(r"\w+", args[0]):
        return bad, []
    if name == "mpset":
        return _outcome(n >= 2, bad)
    if name == "mpunset":
        return _outcome(n == 1, bad)
    return _outcome(n == 2 and re.fullmatch(r"-?\d+", args[1]) is not None, bad)


def _parse_dice(name: str, args: list[str], bad: str) -> Parsed:
    """`mpdamage` (con tipo di danno opzionale) e `mpheal`: `<chi> <XdY>`."""
    if len(args) < 2 or not DICE.fullmatch(args[1]):
        return bad, []
    if name == "mpdamage":
        rest = [a for a in args[2:] if a.lower() != "no_scrap"][:1]
        if rest and rest[0].upper().startswith("DANNO_") and rest[0].upper() not in DAMAGE_TYPES:
            return f"tipo di danno sconosciuto '{rest[0]}' (ammessi: {', '.join(DAMAGE_TYPES)})", []
        return None, []
    return _outcome(len(args) == 2, bad)


def _parse_share(name: str, args: list[str], bad: str) -> Parsed:
    """`mpgiveexp`/`mpgivemoney <chi> <numero> [gmul|gdiv|single]`."""
    n = len(args)
    return _outcome(n in (2, 3) and args[1].isdecimal() and (n == 2 or args[2].lower() in SHARE_MODES), bad)


def _parse_cast(name: str, args: list[str], bad: str) -> Parsed:
    """`mpcast`/`mpscast '<magia>' [chi]`."""
    return _outcome(_cast_args(args) is not None, bad)


def _parse_door(name: str, args: list[str], bad: str) -> Parsed:
    """`mpopen <stanza1> <stanza2> <direzione 0-5>` e `mpclose <stanza1> <stanza2>`."""
    want = 3 if name == "mpopen" else 2
    if len(args) != want or not all(a.isdecimal() for a in args) or (name == "mpopen" and int(args[2]) > 5):
        return bad, []
    return None, [("room", int(args[0])), ("room", int(args[1]))]


def _parse_mpcommand(name: str, args: list[str], bad: str) -> Parsed:
    """`mpcommand <comando>`: il comando non puo' essere un comando MP."""
    if not args:
        return bad, []
    return _outcome(args[0] not in MP_VERBS, "mpcommand non puo' contenere un comando MP")


def _parse_quest(name: str, args: list[str], bad: str) -> Parsed:
    """`mpquest give|complete|fail <chi> <quest>` o `mpquest advance <chi> <quest> <obiettivo>`."""
    n = len(args)
    ok = n >= 3 and args[0].lower() in QUEST_ACTIONS and n == (4 if args[0].lower() == "advance" else 3) and all(re.fullmatch(r"\w+", a) for a in args[2:])
    return _outcome(ok, bad, [("quest", args[2])] if ok else None)


def _parse_at(name: str, args: list[str], bad: str) -> Parsed:
    """`mpat <stanza> <comando>`: il comando non puo' essere un comando MP."""
    if len(args) < 2 or not args[0].isdecimal():
        return bad, []
    if args[1] in MP_VERBS:
        return "mpat non puo' contenere un altro comando MP", []
    return None, [("room", int(args[0]))]


def _parse_load(name: str, args: list[str], bad: str) -> Parsed:
    """`mpload mob <vnum>` o `mpload obj <vnum> [inv]`."""
    n = len(args)
    if n < 2 or args[0] not in ("mob", "obj") or not args[1].isdecimal() or n > (3 if args[0] == "obj" else 2) or (n == 3 and args[2] != "inv"):
        return bad, []
    return None, [("mob" if args[0] == "mob" else "object", int(args[1]))]


def _parse_force(name: str, args: list[str], bad: str) -> Parsed:
    """`mpforce <mob|tutti|gruppo <chi>> <comando>`: solo sui mob, e il comando non puo' essere un comando MP."""
    if len(args) < 2:
        return bad, []
    if args[0] == "$n":
        return "mpforce vale solo sui mob: $n e' di solito un giocatore", []
    if args[1] in MP_VERBS:
        return "mpforce non puo' contenere un comando MP", []
    return None, []


def _room_last(count: int) -> Parser:
    """Un controllo per `count` argomenti l'ultimo dei quali e' un vnum di stanza (`mptransfer <chi> <stanza>`, `mpgoto <stanza>`...)."""

    def parse(name: str, args: list[str], bad: str) -> Parsed:
        ok = len(args) == count and args[-1].isdecimal()
        return _outcome(ok, bad, [("room", int(args[-1]))] if ok else None)

    return parse


def _arity(*counts: int) -> Parser:
    """Un controllo che accetta solo i numeri di argomenti indicati."""
    return lambda name, args, bad: _outcome(len(args) in counts, bad)


def _parse_aggressive(name: str, args: list[str], bad: str) -> Parsed:
    """`mpaggressive <mob|self> <0|1|on|off>`."""
    return _outcome(len(args) == 2 and args[1].lower() in BOOLEANS, bad)


def _parse_position(name: str, args: list[str], bad: str) -> Parsed:
    """`mpposition <chi|self> <1-9>`."""
    return _outcome(len(args) == 2 and args[1].isdecimal() and 1 <= int(args[1]) <= 9, bad)


def _parse_pvar(name: str, args: list[str], bad: str) -> Parsed:
    """`mpsetvar|mpaddvar|mpunsetvar <chi> <nome> ...`: come `mpset`/`mpadd`/`mpunset` dopo il bersaglio."""
    return _parse_var(PVAR_BASE[name], args[1:], bad) if len(args) > 1 else (bad, [])


def _parse_call(name: str, args: list[str], bad: str) -> Parsed:
    """`mpcall <id>`."""
    ok = len(args) == 1 and re.fullmatch(r"\w+", args[0]) is not None
    return _outcome(ok, bad, [("call", args[0])] if ok else None)


def _parse_delay(name: str, args: list[str], bad: str) -> Parsed:
    """`mpdelay <secondi> <azione>`: l'azione non e' un altro `mpdelay`."""
    if len(args) < 2 or not (args[0].isdecimal() and int(args[0]) >= 1):
        return bad, []
    return _outcome(args[1] != "mpdelay", "mpdelay non puo' contenere un altro mpdelay")


def _parse_breath(name: str, args: list[str], bad: str) -> Parsed:
    """`mpbreath <soffio> [chi]`."""
    return _outcome(len(args) in (1, 2) and re.fullmatch(r"\w+", args[0]) is not None, bad, [("breath", args[0])] if args else None)


def _parse_advance(name: str, args: list[str], bad: str) -> Parsed:
    """`mpobtadvance <chi> <contatore> [quanto]`."""
    ok = len(args) in (2, 3) and re.fullmatch(r"\w+", args[1]) is not None and (len(args) == 2 or (args[2].isdecimal() and 1 <= int(args[2]) <= MAX_OBJECTIVE_STEP))
    return _outcome(ok, bad, [("counter", args[1])] if ok else None)


_PARSERS: dict[str, Parser] = {
    "mpsetvar": _parse_pvar, "mpaddvar": _parse_pvar, "mpunsetvar": _parse_pvar,
    "mpcall": _parse_call, "mpdelay": _parse_delay, "mpbreath": _parse_breath, "mpobtadvance": _parse_advance, "mpmovecorpse": _room_last(2),
    "mplog": lambda name, args, bad: _outcome(bool(args), bad), "mphelpclan": _arity(0),
    "mpset": _parse_var, "mpunset": _parse_var, "mpadd": _parse_var,
    "mpdamage": _parse_dice, "mpheal": _parse_dice,
    "mpgiveexp": _parse_share, "mpgivemoney": _parse_share,
    "mpcast": _parse_cast, "mpscast": _parse_cast,
    "mpopen": _parse_door, "mpclose": _parse_door,
    "mpcommand": _parse_mpcommand,
    "mpjunk": _arity(1), "mpscrap": _arity(1), "mpimpugno": _arity(1), "mpposo": _arity(1), "block": _arity(1), "mpkill": _arity(1),
    "mpprendo": _arity(1, 2), "mpmessage": _arity(1, 2),
    "mppurge": _arity(0, 1),
    "mpaggressive": _parse_aggressive,
    "mpposition": _parse_position,
    "mpquest": _parse_quest,
    "mptransfer": _room_last(2),
    "mpgoto": _room_last(1),
    "mpat": _parse_at,
    "mpload": _parse_load,
    "mpforce": _parse_force,
}
"""Il controllo di sintassi di ogni verbo MP."""


def parse(name: str, args: list[str]) -> Parsed:
    """Controlla la sintassi di un comando MP: (errore o `None`, vnum a cui si riferisce)."""
    return _PARSERS[name](name, normalize(name, args), f"uso: {USAGE[name]}")


def _cast_args(args: list[str]) -> tuple[str, str] | None:
    """`'<magia>' [chi]` (o una magia di una sola parola senza apici): il nome della magia e il bersaglio."""
    m = re.fullmatch(r"'([^']+)'(?:\s+(\S+))?|(\w+)(?:\s+(\S+))?", " ".join(args))
    return None if m is None else ((m[1], m[2] or "") if m[1] else (m[3], m[4] or ""))


def _is_mob(ctx: Ctx) -> bool:
    return hasattr(ctx.owner, "is_mob")


def _here(ctx: Ctx) -> Any:
    """La stanza dove si agisce: dove sta il mob, o quella dell'oggetto/stanza che ha il trigger."""
    return ctx.owner.room if _is_mob(ctx) else ctx.room


def _words(c: Any) -> list[str]:
    return [*str(getattr(c, "keywords", "")).lower().split(), *str(getattr(c, "name", "")).lower().split()]


def _find(ctx: Ctx, key: str) -> Any:
    """La creatura nella stanza di chi ha il trigger con quel nome (anche solo l'inizio di una parola)."""
    key = key.lower()
    return next((c for c in _here(ctx).characters_present if c is not ctx.owner and any(w.startswith(key) for w in _words(c))), None)


def _move(who: Any, room: Any) -> None:
    """Sposta in silenzio, senza far scattare uscite ed entrate (come `goto`)."""
    if who.room is room:
        return
    who.silent_move = True
    try:
        room.enter(who)
    finally:
        who.silent_move = False


def _select(ctx: Ctx, who: str) -> list[Any]:
    """`all` (tutti tranne chi ha il trigger), `group` (il gruppo di `$n` presente in stanza) o una creatura per nome."""

    if who.startswith(GROUP_OF):
        leader = _find(ctx, who[len(GROUP_OF):]) or (ctx.actor if ctx.actor is not None and who[len(GROUP_OF):].lower() in _words(ctx.actor) else None)
        return [m for m in group_members(leader) if m.room is _here(ctx)] if leader is not None else []
    mode = GROUP_WORDS.get(who.lower())
    if mode == "all":
        return [c for c in _here(ctx).characters_present if c is not ctx.owner]
    if mode == "group":
        return group_members(ctx.actor) if ctx.actor is not None and ctx.actor.room is _here(ctx) else []
    return [v] if (v := _find(ctx, who)) is not None else []


def _carried(ctx: Ctx, key: str, items: list[Any]) -> list[Any]:
    """Gli oggetti di `items` col vnum o la parola chiave `key` (anche solo l'inizio); `tutto`/`all` li ha tutti."""
    key = key.lower()
    if key in ("tutto", "all"):
        return list(items)
    return [o for o in items if key == str(o.vnum) or any(k.startswith(key) for k in o.keywords.lower().split())][:1]


def _pick_up(args: list[str], ctx: Ctx) -> None:
    """`mpprendo <oggetto|tutto> [contenitore|tutto]`: il mob prende da terra o da un contenitore (a terra o che porta) senza alcun limite."""
    mob, room = ctx.owner, _here(ctx)
    sources: list[tuple[list[Any], Any]] = [(room.objects_present, None)]
    if len(args) == 2:
        boxes = _carried(ctx, args[1], [o for o in [*room.objects_present, *mob.inventory] if getattr(o, "contents", None) is not None and o is not mob])
        sources = [(box.contents, box) for box in boxes]
    for pool, _box in sources:
        for item in _carried(ctx, args[0], list(pool)):
            if item.proto.object_type == "MONEY":
                mob.gold += item.gold
            else:
                mob.inventory.append(item)
            pool.remove(item)


def _put_down(args: list[str], ctx: Ctx) -> None:
    """`mpposo <oggetto|tutto>`: il mob posa a terra senza controlli (stanza senza posa, maledizioni, mani...)."""
    mob, room = ctx.owner, _here(ctx)
    for item in _carried(ctx, args[0], mob.inventory):
        mob.inventory.remove(item)
        room.objects_present.append(item)


def _junk(args: list[str], ctx: Ctx) -> None:
    """`mpjunk`/`mpscrap <oggetto>`: distrugge un oggetto dell'inventario del mob, senza messaggi."""
    mob = ctx.owner
    for item in _carried(ctx, args[0], mob.inventory):
        mob.inventory.remove(item)


def _wield(args: list[str], ctx: Ctx) -> None:
    """`mpimpugno <oggetto>`: il mob impugna senza controlli (mani, peso, restrizioni); l'arma che aveva torna in inventario."""

    mob = ctx.owner
    for item in _carried(ctx, args[0], mob.inventory):
        if P.WIELD in mob.equipped:
            mob.inventory.append(eq.unequip(mob, P.WIELD))
        mob.inventory.remove(item)
        mob.equipped[P.WIELD] = item
        eq.apply_item(mob, P.WIELD, item)


def _target(ctx: Ctx, key: str) -> Any:
    """Il personaggio `key` nella stanza; `self` (o il suo nome) e' chi ha il trigger."""
    mob = ctx.owner
    if hasattr(mob, "is_mob") and (key.lower() == "self" or key.lower() in _words(mob)):
        return mob
    return _find(ctx, key)


def _exit_between(args: list[str], ctx: Ctx, opening: bool) -> None:
    """`mpopen`: crea l'uscita dalla stanza 1 alla stanza 2 nella direzione (0 nord ... 5 giu'), se non c'e' gia'; `mpclose`: toglie tutte
    le uscite dalla stanza 1 alla stanza 2."""

    srv = _srv(ctx)
    first, second = srv.room(int(args[0])), srv.room(int(args[1]))
    if first.is_void or second.is_void:
        return
    if not opening:
        for direction in [d for d, e in first.exits.items() if e.target_vnum == second.vnum]:
            del first.exits[direction]
        return
    direction = Direction(int(args[2]))
    if direction in first.exits:
        log.warning("trigger: mpopen: la stanza %s ha gia' un'uscita %s (usare prima mpclose)", first.vnum, direction.name)
        return
    first.exits[direction] = Exit(direction=direction, target_vnum=second.vnum, room=first)


def _transfer(args: list[str], ctx: Ctx) -> None:
    """`mptransfer <chi|all|group> <stanza>`: porta chi e' nella stanza di chi ha il trigger (un immortale no); smette di combattere;
    un giocatore vede la stanza. `all` tutti, `group` il gruppo di `$n` (nella stessa stanza)."""

    room = _srv(ctx).room(int(args[1]))
    if room.is_void:
        return
    victims = _select(ctx, args[0])
    for victim in cast(list[Any], victims):
        if victim is ctx.owner or victim.room is room or is_immortal(victim):
            continue
        stop_all_fighting_with(victim)
        victim.fighting = None
        victim.silent_move = True
        try:
            victim.move_to_room(room.vnum)
        finally:
            victim.silent_move = False


def _srv(ctx: Ctx) -> Any:
    return ctx.srv or ctx.owner.srv


def _spawn(args: list[str], ctx: Ctx, cap: int) -> None:
    """`mpload mob|obj <vnum> [inv]` nella stanza; oltre `cap` esemplari nel mondo non carica piu' (anti-loop). `inv` vale solo per un mob."""
    srv, vnum = _srv(ctx), int(args[1])
    room = _here(ctx)
    if args[0] == "mob":
        if sum(1 for m in srv.mob_manager.mobs.values() if m.vnum == vnum) >= cap or (new := srv.mob_manager.get_new_instance(vnum)) is None:
            return
        new.home_vnum = room.vnum
        _move(new, room)
        if room.zone is not None:
            room.zone.mobs[new.instance_id] = new
        return
    if sum(1 for o in srv.zone_manager._objects_in_world() if o.vnum == vnum) >= cap:
        return
    try:
        obj = srv.object_manager.get_new_instance(vnum)
    except ValueError:
        return
    if room.zone is not None:
        room.zone.objects[obj.instance_id] = obj
    (ctx.owner.inventory if len(args) == 3 and _is_mob(ctx) else room.objects_present).append(obj)


def _purge(args: list[str], ctx: Ctx) -> bool:
    """`mppurge [chi|oggetto]`: toglie dal gioco mob e oggetti della stanza (mai un giocatore); senza argomento tutto tranne se'.
    Ritorna falso se ha tolto il mob stesso (le azioni dopo non girano); `self` non vale per oggetti e stanze."""

    mob, room = ctx.owner, _here(ctx)
    if args and args[0].lower() == "self":
        if not _is_mob(ctx):
            log.warning("trigger: mppurge self vale solo per i mob")
            return True
        _extract(mob)
        return False
    if args:
        who = _find(ctx, args[0])
        if who is not None:
            if who.is_mob:
                _extract(who)
            return True
        obj = find_item((o for o in room.objects_present if o is not mob), args[0])
        if obj is not None:
            room.objects_present.remove(obj)
        return True
    for c in [c for c in room.characters_present if c is not mob and c.is_mob]:
        _extract(c)
    room.objects_present[:] = [o for o in room.objects_present if o is mob]
    return True


def _set_var(name: str, args: list[str], ctx: Ctx) -> None:
    """`mpset`, `mpunset`, `mpadd`: variabili di stato di chi ha il trigger (`${nome}` nelle azioni, `var:` nelle condizioni)."""

    if name == "mpset":
        engine.set_var(ctx.owner, args[0], " ".join(args[1:]))
    elif name == "mpunset":
        engine.set_var(ctx.owner, args[0], None)
    else:
        have = engine.state_vars(ctx.owner).get(args[0], "0")
        engine.set_var(ctx.owner, args[0], str((int(have) if re.fullmatch(r"-?\d+", have) else 0) + int(args[1])))


def _pvar(name: str, args: list[str], ctx: Ctx) -> None:
    """`mpsetvar`, `mpaddvar`, `mpunsetvar`: variabili persistenti dei giocatori scelti (un mob non ne ha: si salta)."""
    base = PVAR_BASE[name]
    for who in _select(ctx, args[0]):
        if who.is_mob:
            continue
        if base == "mpset":
            engine.set_var(who, args[1], " ".join(args[2:]))
        elif base == "mpunset":
            engine.set_var(who, args[1], None)
        else:
            have = engine.state_vars(who).get(args[1], "0")
            engine.set_var(who, args[1], str((int(have) if re.fullmatch(r"-?\d+", have) else 0) + int(args[2])))


_calls = 0
"""Quanti `mpcall` sono in corso uno dentro l'altro (`triggers.max_call_depth`)."""


def _call(args: list[str], ctx: Ctx) -> bool:
    """`mpcall <id>`: esegue le azioni del trigger con quell'`id` di chi ha il trigger o, se non c'e', del programma di zona; falso se si fermano."""

    global _calls
    cfg = engine.settings(ctx.srv)
    actions = next((t.actions for t in engine.triggers_of(ctx.owner) if t.id == args[0]), None)
    if actions is None and ctx.srv is not None and getattr(ctx.srv, "zone_manager", None) is not None and (program := get_programs(ctx.srv).get(args[0])) is not None:
        actions = program.actions
    if actions is None:
        log.warning("trigger: mpcall %s: nessun trigger o programma con questo id (%s)", args[0], _owner(ctx))
        return True
    if _calls >= cfg.max_call_depth:
        log.warning("trigger: mpcall %s: troppi richiami uno dentro l'altro (%s)", args[0], _owner(ctx))
        return True
    _calls += 1
    try:
        return engine._run(actions, ctx, cfg)
    finally:
        _calls -= 1


def _move_corpse(args: list[str], ctx: Ctx) -> None:
    """`mpmovecorpse <chi> <stanza>`: porta il cadavere di un giocatore (quello che e' nel mondo) nella stanza indicata."""
    from pachimud.object.object import CORPSE_VNUM

    manager = getattr(ctx.srv, "zone_manager", None)
    target = manager.rooms.get(int(args[1])) if manager is not None else None
    if manager is None or target is None:
        log.warning("trigger: mpmovecorpse: la stanza %s non esiste (%s)", args[1], _owner(ctx))
        return
    who = args[0].lower()
    for room in list(manager.rooms.values()):
        for obj in list(room.objects_present):
            if obj.vnum == CORPSE_VNUM and obj.state.get("pc") and who in (str(obj.state.get("of", "")).lower(), obj.short_description.lower().removeprefix("il cadavere di ")):  # il secondo: salvataggi fino alla 0.1.4
                room.objects_present.remove(obj)
                target.objects_present.append(obj)
                return


def _advance_objective(args: list[str], ctx: Ctx) -> None:
    """`mpobtadvance <chi> <contatore> [quanto]`: fa avanzare un contatore degli obiettivi del giocatore (profilo dell'account)."""
    from pachimud.objectives import service  # in funzione: rompe un ciclo di import

    for who in _select(ctx, args[0]):
        if not who.is_mob:
            service.add(who, args[1], int(args[2]) if len(args) > 2 else 1)


def _breathe(args: list[str], ctx: Ctx) -> None:
    """`mpbreath <soffio> [chi]`: il mob soffia (come in combattimento: paura, vittime scelte, tiro salvezza) senza costo in mana; senza `chi` mira a chi
    combatte o a `$n`."""
    from pachimud.fight.breath import _BREATHS, breathe  # in funzione: rompe un ciclo di import

    func = _BREATHS.get(args[0])
    target = _find(ctx, args[1]) if len(args) > 1 else ctx.owner.fighting or (ctx.actor if ctx.actor is not None and ctx.actor.room is ctx.owner.room else None)
    if func is None:
        log.warning("trigger: mpbreath: il soffio '%s' non esiste (%s)", args[0], _owner(ctx))
    elif target is not None:
        breathe(ctx.owner, target, 0, func)


def _help_clan(ctx: Ctx) -> None:
    """`mphelpclan`: i mob con lo stesso `clan_id` del mob nella sua zona (liberi e non in combattimento) accorrono nella sua stanza e attaccano chi combatte."""
    from pachimud.command.registry import execute_command
    from pachimud.mob.behavior import is_free  # in funzione: rompe un ciclo di import

    mob = ctx.owner
    clan = getattr(mob, "clan_id", None)
    srv = ctx.srv
    if not clan or srv is None:
        return
    zone_id = getattr(mob.room, "zone_id", None)
    enemy = mob.fighting
    for friend in list(srv.mob_manager.mobs.values()):
        if friend is mob or getattr(friend, "clan_id", None) != clan or friend.room is None or friend.fighting is not None or not is_free(friend):
            continue
        if getattr(friend.room, "zone_id", None) != zone_id:
            continue
        _move(friend, mob.room)
        if enemy is not None and enemy.room is mob.room:
            execute_command(friend, "attack", _words(enemy)[0])


def _roll(dice: str) -> int:
    """Tira `XdY`."""

    m = DICE.fullmatch(dice)
    assert m is not None
    return sum(randint(1, int(m[2])) for _ in range(int(m[1])))


def _hurt(args: list[str], ctx: Ctx) -> None:
    """`mpdamage`: danno `XdY` a chi, a tutti o al gruppo di `$n`, senza messaggi (come `mpheal`; usate `mpecho*`); passa per resistenze,
    immunita' e santuario, nessuno combatte. Un immortale non lo subisce. `no_scrap` (danno ai danni dell'equipaggiamento) e il
    nome dell'elemento (l'"assassino") non esistono in PachiMud: si ignorano."""
    from pachimud.character.saving import is_immortal, is_immortal_mob  # in funzione: rompe un ciclo di import

    option = next((a.upper() for a in args[2:] if a.upper().startswith("DANNO_")), "")
    for victim in _select(ctx, args[0]):
        if victim.is_dead or is_immortal(victim) or is_immortal_mob(victim):
            continue
        amount = max(pre_proc_dam(victim, DAMAGE_TYPES.get(option) or None, _roll(args[1])), 0)
        if amount > 0 and victim.is_affected("SANCTUARY"):
            amount //= 2
        victim.take_damage(amount)
        if not victim.is_dead:
            update_pos(victim)


def _heal(args: list[str], ctx: Ctx) -> None:
    """`mpheal`: guarisce `XdY` punti ferita (fino al massimo), senza messaggi."""

    for victim in _select(ctx, args[0]):
        if not victim.is_dead:
            victim.hit_points_current = min(victim.hit_points_max, victim.hit_points_current + _roll(args[1]))
            update_pos(victim)


def _owner(ctx: Ctx) -> str:
    """Chi ha il trigger, per i log: mob, oggetto o stanza col vnum e il nome, e la stanza e la zona dove agisce."""
    room = _here(ctx)
    kind = "mob" if _is_mob(ctx) else "stanza" if ctx.owner is room else "oggetto"
    zone = getattr(getattr(room, "zone", None), "zone_id", None) or "?"
    return f"{kind} {getattr(ctx.owner, 'vnum', '?')} {engine._name(ctx.owner)!r} (stanza {getattr(room, 'vnum', '?')}, zona {zone})"


def _give(name: str, args: list[str], ctx: Ctx) -> None:
    """`mpgiveexp`/`mpgivemoney`: esperienza (con le regole di `gain_exp`) o monete al giocatore, a tutto il gruppo (`gmul`) o diviso
    nel gruppo (`gdiv`); `single` (default) solo a lui. I mob non ricevono nulla. Oltre `triggers.max_give_exp|money` si taglia."""
    from pachimud.character.leveling import gain_exp  # in funzione: rompe un ciclo di import

    victim = _select(ctx, args[0])[:1]
    if not victim:
        return
    mode = args[2].lower() if len(args) == 3 else "single"
    group = [m for m in (group_members(victim[0]) or victim if mode != "single" else victim) if not m.is_mob]
    if not group:
        return
    cfg = engine.settings(_srv(ctx))
    cap = cfg.max_give_exp if name == "mpgiveexp" else cfg.max_give_money
    if int(args[1]) > cap:
        log.warning("trigger: %s %s oltre il tetto (triggers.%s = %s), ridotto: %s", name, args[1],
                    "max_give_exp" if name == "mpgiveexp" else "max_give_money", cap, _owner(ctx))
    amount = min(int(args[1]), cap) // (len(group) if mode == "gdiv" else 1)
    for who in group:
        if name == "mpgiveexp":
            who.message(who.t("fight.exp", exp=amount))
            if is_player(who):
                gain_exp(who, amount)
        else:
            who.gold += amount
            who.message(who.t("trigger.money", gold=amount))


def _quest(args: list[str], ctx: Ctx) -> None:
    """`mpquest give|advance|complete|fail <chi> <quest> [obiettivo]`: avvia, fa avanzare, completa o abbandona una quest di zona di un
    giocatore nella stanza (un mob non ha quest); un'azione impossibile (requisiti, obiettivi non fatti) non fa nulla."""

    action, qid = args[0].lower(), args[2]
    who: Any = _find(ctx, args[1])
    if who is None and ctx.actor is not None and args[1].lower() in _words(ctx.actor):
        who = ctx.actor
    quest = get_book(_srv(ctx)).quests.get(qid)
    if who is None or who.is_mob or getattr(who, "player", None) is None or quest is None:
        log.warning("trigger: mpquest %s: giocatore %r o quest %r non trovati", action, args[1], qid)
        return
    if action == "give":
        state.start(who, quest)
    elif action == "advance":
        state.advance(who, quest, args[3])
    elif action == "complete":
        state.complete(who, quest)
    else:
        state.abandon(who, quest)


def _block(ctx: Ctx) -> None:
    """`block`: ferma l'azione in corso (il bersaglio e' sempre chi l'ha tentata)."""
    if ctx.consumed is not None:
        ctx.consumed.append(True)


def _cast_spell(name: str, args: list[str], ctx: Ctx) -> None:
    """`mpcast`/`mpscast '<magia>' [chi]`: il mob lancia la magia (la seconda senza messaggi)."""
    from pachimud.skill.casting import cast_for_trigger

    mob = ctx.owner
    spell, who = cast(tuple[str, str], _cast_args(args))
    cast_for_trigger(mob, spell, who, lambda key: mob if key.lower() == "self" else _find(ctx, key), silent=name == "mpscast")


def _message(args: list[str], ctx: Ctx) -> None:
    """`mpmessage <chiave> [chiave per $n]`: testi dei cataloghi delle lingue, ognuno nella lingua di chi legge, con `{player}` il mob e
    `{target}` `$n`. Senza la seconda chiave la prima va a tutta la stanza, `$n` compreso."""
    mob, victim = ctx.owner, ctx.actor
    if len(args) > 1 and victim is not None:
        mob.qrm(to_target=(victim, args[1]), to_room=args[0])
    else:
        mob.qrm(to_room=args[0], params={"target": victim.name} if victim is not None else None)


def _run_command(args: list[str], ctx: Ctx) -> None:
    """`mpcommand <comando>`: il mob esegue un comando normale, senza controlli di posizione."""
    from pachimud.command.registry import execute_command

    mob = ctx.owner
    position, mob.wait_until = mob.position, 0.0
    mob.position = max(position, Position.STANDING) if position != Position.FIGHTING else position
    try:
        execute_command(mob, args[0], *args[1:])
    finally:
        if mob.position == Position.STANDING and not mob.is_dead:
            mob.position = position


def _set_aggressive(args: list[str], ctx: Ctx) -> None:
    """`mpaggressive <mob|self> <0|1|on|off>`: aggiunge o toglie il flag AGGRESSIVE a un mob."""
    who = _target(ctx, args[0])
    if who is not None and who.is_mob:
        who.flags[:] = [f for f in who.flags if f.upper() != "AGGRESSIVE"] + (["AGGRESSIVE"] if BOOLEANS[args[1].lower()] else [])


def _set_position(args: list[str], ctx: Ctx) -> None:
    """`mpposition <chi|self> <1-9>`: cambia la posizione di un personaggio vivo."""

    who = _target(ctx, args[0])
    if who is not None and not who.is_dead:
        who.position = Position(int(args[1]))


def _goto(args: list[str], ctx: Ctx) -> None:
    """`mpgoto <stanza>`: il mob si sposta (smette di combattere)."""
    room = _srv(ctx).room(int(args[0]))
    if not room.is_void:
        from pachimud.fight.combat import stop_all_fighting_with

        mob = ctx.owner
        stop_all_fighting_with(mob)
        mob.fighting = None
        _move(mob, room)


def _at(args: list[str], ctx: Ctx) -> None:
    """`mpat <stanza> <comando>`: esegue il comando come se si fosse in quella stanza (il mob poi torna dov'era)."""
    from pachimud.trigger import engine

    mob, here = ctx.owner, _here(ctx)
    room = _srv(ctx).room(int(args[0]))
    if room.is_void:
        return
    if not _is_mob(ctx):  # oggetti e stanze non si spostano: cambia solo la stanza dove agisce il comando
        engine.execute(" ".join(args[1:]), replace(ctx, room=room))
        return
    _move(mob, room)
    try:
        engine.execute(" ".join(args[1:]), replace(ctx, room=room))
    finally:
        if not mob.is_dead:
            _move(mob, here)


def _kill(args: list[str], ctx: Ctx) -> None:
    """`mpkill <chi>`: il mob attacca chi e' nella stanza."""
    from pachimud.command.registry import execute_command

    if _find(ctx, args[0]) is not None:
        execute_command(ctx.owner, "attack", args[0])


def _force(args: list[str], ctx: Ctx) -> None:
    """`mpforce <chi> <comando>`: costringe i mob scelti (mai un giocatore) a eseguire il comando."""
    from pachimud.command.registry import execute_command

    for who in _select(ctx, args[0]):
        if who is not ctx.owner and who.is_mob and getattr(who, "player", None) is None:
            execute_command(cast(Any, who), args[1], *args[2:])


_HANDLERS: dict[str, Callable[[str, list[str], Ctx, int], None]] = {
    "mpset": lambda name, args, ctx, cap: _set_var(name, args, ctx),
    "mpunset": lambda name, args, ctx, cap: _set_var(name, args, ctx),
    "mpadd": lambda name, args, ctx, cap: _set_var(name, args, ctx),
    "block": lambda name, args, ctx, cap: _block(ctx),
    "mpdamage": lambda name, args, ctx, cap: _hurt(args, ctx),
    "mpheal": lambda name, args, ctx, cap: _heal(args, ctx),
    "mpgiveexp": lambda name, args, ctx, cap: _give(name, args, ctx),
    "mpgivemoney": lambda name, args, ctx, cap: _give(name, args, ctx),
    "mpquest": lambda name, args, ctx, cap: _quest(args, ctx),
    "mpcast": lambda name, args, ctx, cap: _cast_spell(name, args, ctx),
    "mpscast": lambda name, args, ctx, cap: _cast_spell(name, args, ctx),
    "mpopen": lambda name, args, ctx, cap: _exit_between(args, ctx, True),
    "mpclose": lambda name, args, ctx, cap: _exit_between(args, ctx, False),
    "mpcommand": lambda name, args, ctx, cap: _run_command(args, ctx),
    "mpprendo": lambda name, args, ctx, cap: _pick_up(args, ctx),
    "mpposo": lambda name, args, ctx, cap: _put_down(args, ctx),
    "mpjunk": lambda name, args, ctx, cap: _junk(args, ctx),
    "mpscrap": lambda name, args, ctx, cap: _junk(args, ctx),
    "mpimpugno": lambda name, args, ctx, cap: _wield(args, ctx),
    "mpaggressive": lambda name, args, ctx, cap: _set_aggressive(args, ctx),
    "mpposition": lambda name, args, ctx, cap: _set_position(args, ctx),
    "mptransfer": lambda name, args, ctx, cap: _transfer(args, ctx),
    "mpgoto": lambda name, args, ctx, cap: _goto(args, ctx),
    "mpat": lambda name, args, ctx, cap: _at(args, ctx),
    "mpload": lambda name, args, ctx, cap: _spawn(args, ctx, cap),
    "mpkill": lambda name, args, ctx, cap: _kill(args, ctx),
    "mpforce": lambda name, args, ctx, cap: _force(args, ctx),
    "mpsetvar": lambda name, args, ctx, cap: _pvar(name, args, ctx),
    "mpaddvar": lambda name, args, ctx, cap: _pvar(name, args, ctx),
    "mpunsetvar": lambda name, args, ctx, cap: _pvar(name, args, ctx),
    "mplog": lambda name, args, ctx, cap: log.info("trigger: %s: %s", _owner(ctx), " ".join(args)),
    "mpmovecorpse": lambda name, args, ctx, cap: _move_corpse(args, ctx),
    "mpobtadvance": lambda name, args, ctx, cap: _advance_objective(args, ctx),
    "mpbreath": lambda name, args, ctx, cap: _breathe(args, ctx),
    "mphelpclan": lambda name, args, ctx, cap: _help_clan(ctx),
    "mpmessage": lambda name, args, ctx, cap: _message(args, ctx),
}
"""L'esecuzione di ogni verbo MP (`mppurge` e `mpcall` sono a parte: possono fermare le azioni; `mpdelay` lo gestisce il motore)."""


def run(name: str, args: list[str], ctx: Ctx, cap: int) -> bool:
    """Esegue un comando MP; ritorna falso se il mob non c'e' piu' (le altre azioni si fermano)."""
    from pachimud.trigger import engine

    err, _refs = parse(name, args)
    args = normalize(name, args)
    here = _here(ctx)
    if err or here is None or here.is_void:
        log.warning("trigger: %s non eseguibile per %s: %s", name, engine._name(ctx.owner), err or "non e' in una stanza")
        return True
    if name == "mppurge":
        return _purge(args, ctx)
    if name == "mpcall":
        return _call(args, ctx)
    _HANDLERS[name](name, args, ctx, cap)
    return True
