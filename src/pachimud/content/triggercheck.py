"""Controlli di `pachimud validate` sui trigger e sui programmi (`mpcall`) di mob, oggetti e stanze (`docs/trigger.md`).

Codici: `trigger-id-duplicate`, `trigger-type-not-allowed`, `trigger-command-unknown`, `trigger-command-invalid`, `trigger-variable-unknown`,
`trigger-condition-unknown`, `trigger-condition-invalid`, `trigger-effect-unknown`, `trigger-quest-missing`, `trigger-mob-missing`,
`trigger-object-missing`, `trigger-call-missing`, `trigger-give-capped`, `breath-unknown`, `race-unknown`, `class-unknown`."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pachimud.character.race.enums import AffectedByFlags
from pachimud.command import discover_commands
from pachimud.command.registry import COMMANDS
from pachimud.fight.breath import known_breaths
from pachimud.object.enums import ObjectWearPosition
from pachimud.trigger import functions as fn
from pachimud.trigger import mpcommands
from pachimud.trigger.engine import CMP
from pachimud.trigger.registry import ACTIONS, CONDITIONS
from pachimud.trigger.schema import MOB_ONLY_MP, MP_VERBS, OWNER_TYPES, ROOM_VERBS, VAR_REF, VARIABLES, Condition, IfBlock

from .report import ERROR, WARNING, Report, yaml_line


def check_programs(report: Report, files: list[tuple[Any, Path]], races: Any, classes: Any, forms: dict[str, dict[Any, Any]]) -> dict[str, Any]:
    """I programmi dei `program*.yaml` (`mpcall`): id unici e azioni valide (come per un mob: l'id del possessore si sa solo in gioco)."""
    found: dict[str, Any] = {}
    for data, file in files:
        for i, program in enumerate(data.programs):
            if program.id in found:
                report.add(ERROR, "trigger-id-duplicate", f"programma '{program.id}': l'id e' gia' usato", file, yaml_line(file, ("programs", i, "id")))
            found[program.id] = program
    for data, file in files:
        for i, program in enumerate(data.programs):
            check_actions(report, f"programma {program.id}", "mob", program.actions, file, lambda *k, i=i, file=file: yaml_line(file, ("programs", i, *k)),
                           ("actions",), races, classes, {**forms, "call": found})
    return found


def check_all_triggers(report: Report, mobs: dict[int, Any], objects: dict[int, Any], rooms: dict[int, Any], races: Any, classes: Any,
                        quests: dict[str, Any] | None = None, programs: dict[str, Any] | None = None) -> None:
    """I trigger di mob, oggetti e stanze: comandi, variabili e condizioni (il tipo e l'argomento li controlla lo schema)."""
    for kind, key, table in (("mob", "mobs", mobs), ("object", "objects", objects), ("room", "rooms", rooms)):
        for vnum, (_zone, file, i, owner) in table.items():
            field_ = "scripts" if kind == "object" else "triggers"
            if getattr(owner, field_, None):
                check_triggers(report, f"{kind} {vnum}", kind, owner, file, lambda *k, i=i, key=key, file=file: yaml_line(file, (key, i, *k)), races, classes, field_,
                                forms={"room": rooms, "mob": mobs, "object": objects, "quest": quests or {}, "program": programs or {}})


def _check_condition(report: Report, where: str, kind: str, c: Condition, loc: tuple[Any, ...], file: Path, at: Any, races: Any, classes: Any,
                     forms: dict[str, dict[Any, Any]]) -> None:
    """Chiavi, confronti, razze e classi di una condizione e, ricorsivamente, delle alternative di `or`."""
    _check_condition_fields(report, where, c, loc, file, at, races, classes)
    _check_functions(report, where, c, file, at, loc, forms, classes)
    _check_condition_memory(report, where, c, loc, file, at, forms)
    if kind != "mob" and c.who == "i":
        report.add(ERROR, "trigger-condition-invalid", f"{where}: 'who: i' vale solo per i mob", file, at(*loc, "who"))

    for j, alt in enumerate(c.or_ or []):
        _check_condition(report, where, kind, alt, (*loc, "or", j), file, at, races, classes, forms)


def _check_condition_fields(report: Report, where: str, c: Condition, loc: tuple[Any, ...], file: Path, at: Any, races: Any, classes: Any) -> None:
    """Le chiavi proprie di una condizione: nomi conosciuti, confronti numerici, ora, effetto, razza e classe."""
    for extra in sorted(set(c.model_extra or {}) - set(CONDITIONS)):  # le condizioni scritte in Python si riconoscono
        report.add(ERROR, "trigger-condition-unknown", f"{where}: la condizione '{extra}' non esiste", file, at(*loc))
    for field_, value in (("level", c.level), ("hp", c.hp), ("time", c.time), ("vnum", c.vnum), ("inroom", c.inroom), ("position", c.position),
                          ("gold", c.gold), ("mana", c.mana), ("move", c.move), ("hit_points", c.hit_points)):
        if value is not None and not CMP.fullmatch(str(value)):
            report.add(ERROR, "trigger-condition-invalid", f"{where}: '{field_}: {value}' non e' un numero o un confronto (es. '>= 10')", file, at(*loc, field_))
    if c.time is not None and (m := CMP.fullmatch(str(c.time))) and not 0 <= int(m[2]) <= 23:
        report.add(ERROR, "trigger-condition-invalid", f"{where}: 'time: {c.time}' deve essere un'ora tra 0 e 23", file, at(*loc, "time"))
    if c.has_effect and c.has_effect.upper() not in AffectedByFlags.__members__:
        report.add(WARNING, "trigger-effect-unknown", f"{where}: l'effetto '{c.has_effect}' non e' tra quelli noti (AffectedByFlags)", file, at(*loc, "has_effect"))
    if c.race and c.race not in races:
        report.add(ERROR, "race-unknown", f"{where}: la razza '{c.race}' dell'if non esiste", file, at(*loc, "race"))
    if c.class_ and c.class_ not in classes:
        report.add(ERROR, "class-unknown", f"{where}: la classe '{c.class_}' dell'if non esiste", file, at(*loc, "class"))


def _check_condition_memory(report: Report, where: str, c: Condition, loc: tuple[Any, ...], file: Path, at: Any, forms: dict[str, dict[Any, Any]]) -> None:
    """Le chiavi `quest:` (quest che esiste, stato valido) e `var:` (nome valido) di una condizione."""
    for qid, want in (c.quest or {}).items():
        if forms.get("quest") is not None and qid not in forms["quest"]:
            report.add(ERROR, "trigger-quest-missing", f"{where}: quest: la quest '{qid}' non esiste", file, at(*loc, "quest", qid))
        if str(want).strip().lower() not in ("none", "active", "ready", "done"):
            report.add(ERROR, "trigger-condition-invalid", f"{where}: 'quest: {qid}: {want}' non e' uno stato (none, active, ready, done)", file, at(*loc, "quest", qid))
    for var_name in c.var or {}:
        if not re.fullmatch(r"\w+", var_name):
            report.add(ERROR, "trigger-condition-invalid", f"{where}: 'var: {var_name}' non e' un nome di variabile valido", file, at(*loc, "var"))


def check_actions(report: Report, where: str, kind: str, actions: list[Any], file: Path, at: Any, path: tuple[Any, ...], races: Any, classes: Any,
                  forms: dict[str, dict[Any, Any]]) -> None:
    """Comandi, variabili e condizioni di una lista di azioni (anche dentro gli `if`)."""

    discover_commands()
    for k, action in enumerate(actions):
        here = (*path, k)
        if isinstance(action, IfBlock):
            _check_condition(report, where, kind, action.if_, (*here, "if"), file, at, races, classes, forms)
            check_actions(report, where, kind, action.then, file, at, (*here, "then"), races, classes, forms)
            check_actions(report, where, kind, action.else_, file, at, (*here, "else"), races, classes, forms)
            continue
        name = action.split()[0] if action.split() else ""
        if name not in ROOM_VERBS and name not in ACTIONS and (name not in MP_VERBS or (kind != "mob" and name in MOB_ONLY_MP)) and (kind != "mob" or name not in COMMANDS):
            why = "esiste" if kind == "mob" else "e' ammesso (oggetti e stanze hanno mpecho*, mpasound, mpload, mppurge, mptransfer, mpat, mpset, mpunset, mpadd, mpdamage, mpheal, mpgiveexp, mpgivemoney, mpopen, mpclose, mpaggressive, mpposition, block)"
            report.add(ERROR, "trigger-command-unknown", f"{where}: il comando '{name}' non {why}", file, at(*here))
        elif name in MP_VERBS:
            _check_mp(report, where, name, action.split()[1:], forms, file, at(*here), COMMANDS, kind)
            if name == "mpdelay" and len(action.split()) > 2:  # l'azione dentro l'attesa e' un'azione come le altre
                check_actions(report, where, kind, [" ".join(action.split()[2:])], file, lambda *_k, here=here: at(*here), (), races, classes, forms)
        for var in re.findall(r"\$(.)", VAR_REF.sub("", action)):
            if var not in VARIABLES:
                report.add(ERROR, "trigger-variable-unknown", f"{where}: la variabile '${var}' non esiste", file, at(*here))


def _fn_numbers(c: Any, bad: Callable[..., None]) -> None:
    """Chiavi numeriche di una condizione: devono essere un numero o un confronto (`>= 3`); `objtype` anche un tipo di oggetto."""
    from pachimud.trigger.engine import CMP

    for key in (*fn.NUMBER_KEYS[:-1], *fn.CHAR_NUMBER_KEYS):
        value = getattr(c, key)
        if value is not None and not CMP.fullmatch(str(value)):
            bad(key, f"'{value}' non e' un numero o un confronto (es. '>= 3')")
    if c.objtype is not None and not (CMP.fullmatch(str(c.objtype)) or fn.object_type_name(str(c.objtype))):
        bad("objtype", f"'{c.objtype}' non e' un tipo di oggetto (ObjectType, 'arma', 'armatura' o un numero)")


def _fn_counts(report: Report, where: str, c: Any, file: Path, at: Any, loc: tuple[Any, ...], forms: dict[str, dict[Any, Any]], bad: Callable[..., None]) -> None:
    """Le chiavi `vnum: confronto` (`mobexists`, `objexists`, `otypehere`...): confronto valido e vnum (o tipo) esistente."""
    from pachimud.trigger.engine import CMP

    for key in fn.COUNT_KEYS:
        for arg, expr in (getattr(c, key) or {}).items():
            if not CMP.fullmatch(str(expr)):
                bad(key, f"'{expr}' non e' un numero o un confronto (es. '> 0')", arg)
            if key in fn.TYPE_KEYS:
                if fn.object_type_name(str(arg)) is None:
                    bad(key, f"'{arg}' non e' un tipo di oggetto (ObjectType, 'arma', 'armatura' o un numero)", arg)
            elif not str(arg).isdigit():
                bad(key, f"'{arg}' non e' un vnum", arg)
            elif key == "mobexists" or key == "mobinroom":
                if forms.get("mob") and int(arg) not in forms["mob"]:
                    report.add(ERROR, "trigger-mob-missing", f"{where}: {key}: il mob {arg} non esiste", file, at(*loc, key, arg))
            elif forms.get("object") and int(arg) not in forms["object"]:
                report.add(ERROR, "trigger-object-missing", f"{where}: {key}: l'oggetto {arg} non esiste", file, at(*loc, key, arg))


def _fn_names(report: Report, where: str, c: Any, file: Path, at: Any, loc: tuple[Any, ...], classes: Any, bad: Callable[..., None]) -> None:
    """`stat`, tipi di danno (`isresistant`...), classe di `hasmonoclass` e vnum di `isholding`/`iswearing`."""
    from pachimud.trigger.engine import CMP

    for short, expr in (c.stat or {}).items():
        if not CMP.fullmatch(str(expr)):
            bad("stat", f"'{expr}' non e' un numero o un confronto (es. '> 15')", short)
    for key in ("isresistant", "isimmune", "issusceptible"):
        value = getattr(c, key)
        if value is not None and fn.damage_flag(str(value)) is None and not (key == "isimmune" and str(value).strip().upper().replace(" ", "_") in (*fn.WEAPON_IMMUNITY, "BLOCCO")):
            bad(key, f"'{value}' non e' un tipo di danno noto (FUOCO, FREDDO, ELETTRICITA, ENERGIA, VELENO, ACIDO, RISUCCHIO, ARMI_SMUSSATE, ARMI_DA_TAGLIO, "
                     "ARMI_A_PUNTA, INCANTARE, o un nome di ResistanceFlags)")
    numbers = fn.class_numbers(None)
    if c.hasmonoclass is not None and str(c.hasmonoclass).strip().lower() not in {*map(str, numbers), *numbers.values(), *classes} \
            and not str(c.hasmonoclass).strip().isdigit():  # un numero oltre il 10 e' l'index di una classe di un pacchetto
        report.add(WARNING, "class-unknown", f"{where}: hasmonoclass: '{c.hasmonoclass}' non e' un numero di classe ne' un id noto", file, at(*loc, "hasmonoclass"))
    _fn_places(c, bad)


def _fn_places(c: Any, bad: Callable[..., None]) -> None:
    """Oggetti e posti di una condizione: `isholding`/`iswearing`, `hasslotfilled`, direzioni di `opened`, `objval` e nomi di `pvar`."""
    from pachimud.trigger.engine import CMP

    for key in ("isholding", "iswearing"):
        if getattr(c, key) is not None and not str(getattr(c, key)).isdigit():
            bad(key, f"'{getattr(c, key)}' non e' un vnum")
    if c.hasslotfilled is not None and str(c.hasslotfilled).strip().upper() not in ObjectWearPosition.__members__:
        bad("hasslotfilled", f"'{c.hasslotfilled}' non e' una posizione (ObjectWearPosition: {', '.join(ObjectWearPosition.__members__)})")
    for name in c.opened or {}:
        if name.strip().lower() not in fn.DIRECTIONS:
            bad("opened", f"'{name}' non e' una direzione (nord, est, sud, ovest, alto, basso o l'inglese)", name)
    for field_, expr in (c.objval or {}).items():
        if not CMP.fullmatch(str(expr)):
            bad("objval", f"'{expr}' non e' un numero o un confronto (es. '>= 2')", field_)
    for name in c.pvar or {}:
        if not re.fullmatch(r"\w+", name):
            bad("pvar", f"'{name}' non e' un nome di variabile valido", name)


def _check_functions(report: Report, where: str, c: Any, file: Path, at: Any, loc: tuple[Any, ...], forms: dict[str, dict[Any, Any]], classes: Any) -> None:
    """Le funzioni di verifica di MUDProg di una condizione (`trigger/functions.py`): confronti, argomenti, tipi e vnum esistenti."""

    def bad(key: str, why: str, *sub: Any) -> None:
        report.add(ERROR, "trigger-condition-invalid", f"{where}: '{key}': {why}", file, at(*loc, key, *sub))

    _fn_numbers(c, bad)
    _fn_counts(report, where, c, file, at, loc, forms, bad)
    _fn_names(report, where, c, file, at, loc, classes, bad)


DYNAMIC_ARG = re.compile(r"\$\{\w+\}|\$.")
"""Una variabile in un argomento di un comando MP (`${nome}` o `$x`): il valore si sa solo in gioco."""


def _check_mp(report: Report, where: str, name: str, args: list[str], tables: dict[str, dict[Any, Any]], file: Path, line: int | None, commands: Any,
              kind: str = "mob") -> None:
    """Un comando MP: sintassi, vnum esistenti (stanza, mob, oggetto) e comando interno di `mpat`/`mpforce`."""

    err, refs = mpcommands.parse(name, args)
    if err == f"uso: {mpcommands.USAGE[name]}" and (dynamic := {DYNAMIC_ARG.sub("1", a) for a in args if "$" in a}):
        # `${var}` e `$x` diventano testo solo in gioco (`expand` prima di `parse`): qui valgono come un numero qualunque, e i vnum che
        # ne vengono non si cercano. shortcut: dove serve una parola (`gmul`, `mob|obj`, `give`...) una variabile resta un errore.
        err, refs = mpcommands.parse(name, [DYNAMIC_ARG.sub("1", a) for a in args])
        refs = [r for r in refs if str(r[1]) not in dynamic]
    args = mpcommands.normalize(name, args)
    if err:
        report.add(ERROR, "trigger-command-invalid", f"{where}: {name}: {err}", file, line)
        return
    _check_mp_refs(report, where, name, refs, tables, file, line)
    _check_mp_values(report, where, name, args, tables, file, line, kind)
    _check_mp_inner(report, where, name, args, file, line, commands, kind)


def _check_mp_refs(report: Report, where: str, name: str, refs: list[tuple[str, Any]], tables: dict[str, dict[Any, Any]], file: Path, line: int | None) -> None:
    """I vnum e gli id che un comando MP nomina (stanza, mob, oggetto, quest, trigger da chiamare, soffio) esistono."""
    for ref_kind, vnum in refs:
        if ref_kind == "call" and "call" in tables and vnum not in tables["call"] and "$" not in str(vnum):
            report.add(ERROR, "trigger-call-missing", f"{where}: {name}: nessun trigger di questo possessore ne' programma di zona ha l'id '{vnum}'", file, line)
        elif ref_kind == "breath" and "$" not in str(vnum) and vnum not in known_breaths():
            report.add(ERROR, "breath-unknown", f"{where}: {name}: il soffio '{vnum}' non e' registrato", file, line)
        elif ref_kind in tables and vnum not in tables[ref_kind]:
            label = {"room": "la stanza", "mob": "il mob", "object": "l'oggetto", "quest": "la quest"}[ref_kind]
            report.add(ERROR, f"trigger-{ref_kind}-missing", f"{where}: {name}: {label} {vnum} non esiste", file, line)


def _check_mp_values(report: Report, where: str, name: str, args: list[str], tables: dict[str, dict[Any, Any]], file: Path, line: int | None, kind: str) -> None:
    """Gli argomenti con un significato proprio: obiettivo di `mpquest advance`, tetto di `mpgiveexp`/`mpgivemoney`, `mppurge self`."""
    if name == "mpquest" and args[0].lower() == "advance" and (quest := tables["quest"].get(args[2])) is not None \
            and args[3] not in {o.id for o in quest.objectives}:
        report.add(ERROR, "trigger-command-invalid", f"{where}: mpquest: la quest {args[2]} non ha l'obiettivo '{args[3]}'", file, line)
    if name in ("mpgiveexp", "mpgivemoney") and args[1].isdecimal() and int(args[1]) > (cap := report.triggers.max_give_exp if name == "mpgiveexp" else report.triggers.max_give_money):
        report.add(WARNING, "trigger-give-capped", f"{where}: {name} {args[1]}: oltre il tetto {cap} (triggers.max_give_{name[6:]}), il gioco lo riduce", file, line)
    if name == "mppurge" and args == ["self"] and kind != "mob":
        report.add(ERROR, "trigger-command-invalid", f"{where}: mppurge self vale solo per i mob", file, line)


def _check_mp_inner(report: Report, where: str, name: str, args: list[str], file: Path, line: int | None, commands: Any, kind: str) -> None:
    """Il comando interno di `mpat`/`mpforce`/`mpcommand` esiste; oggetti e stanze possono usare solo i verbi di stanza."""
    inner = args[1:] if name in ("mpat", "mpforce") else args if name == "mpcommand" else []
    if inner and kind != "mob" and inner[0] not in ROOM_VERBS:
        report.add(ERROR, "trigger-command-unknown", f"{where}: {name}: oggetti e stanze possono usare solo mpecho, mpechoat, mpechoaround", file, line)
    elif inner and inner[0] not in commands and inner[0] not in ROOM_VERBS:
        report.add(ERROR, "trigger-command-unknown", f"{where}: {name}: il comando '{inner[0]}' non esiste", file, line)


def check_triggers(report: Report, where: str, kind: str, owner: Any, file: Path, at: Any, races: Any, classes: Any, field_: str,
                    forms: dict[str, dict[Any, Any]]) -> None:
    """Tipo ammesso per chi lo possiede e azioni dei trigger (`trigger N` parte da 0, come lo legge l'editor)."""

    triggers = getattr(owner, field_)
    ids = [t.id for t in triggers if t.id]
    forms = {**forms, "call": {**forms.get("program", {}), **dict.fromkeys(ids)}}
    for n, trigger in enumerate(triggers):
        here = f"{where}, trigger {n}"
        if trigger.id and ids.count(trigger.id) > 1:
            report.add(ERROR, "trigger-id-duplicate", f"{here}: l'id '{trigger.id}' e' usato da piu' trigger dello stesso possessore", file, at(field_, n, "id"))
        if trigger.type not in OWNER_TYPES[kind]:
            report.add(ERROR, "trigger-type-not-allowed", f"{here}: il tipo '{trigger.type}' non vale per un {kind} (ammessi: {', '.join(OWNER_TYPES[kind])})", file, at(field_, n, "type"))
        check_actions(report, here, kind, trigger.actions, file, at, (field_, n, "actions"), races, classes, forms)
