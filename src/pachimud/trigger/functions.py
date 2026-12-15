"""Le funzioni di verifica di MUDProg  come chiavi di una condizione `if`.

Tre famiglie: quelle sul mondo intorno a chi ha il trigger (`world_checks`: esistenza e conteggi, tempo, oggetto dell'evento),
quelle su un personaggio (`who_checks`: caratteristiche, proprieta', gruppo, combattimento, oggetti portati) e i nomi che le
descrivono (`WORLD_KEYS`, `WHO_KEYS`) per sapere se una condizione ne usa qualcuna.
Il confronto e' quello di `engine.compare` (un numero o `">= 3"`); le funzioni con argomento (`mobexists(1000) > 0`) si scrivono
come mappa `argomento: confronto` (`mobexists: {1000: "> 0"}`)."""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING, Any
from pachimud.character.race.enums import ResistanceFlags
from pachimud.config.layers import load_layered
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.quest.state import state_of
from pachimud.object.enums import ObjectType
from pachimud.character.body import age_years

if TYPE_CHECKING:
    from pachimud.trigger.engine import Ctx
    from pachimud.trigger.schema import Condition

WORLD_COUNT_KEYS = ("mobexists", "objexists", "mobinroom", "ovnumhere", "ovnumroom", "otypehere", "ovnumherecomplete", "otyperoom")
"""Funzioni sul mondo intorno a chi ha il trigger, con argomento e confronto sul conteggio: la mappa `argomento -> confronto`."""
WHO_COUNT_KEYS = ("ovnuminv", "ovnumwear", "ovnumcarry", "otypeinv", "otypewear", "otypecarry")
"""Come `WORLD_COUNT_KEYS`, sugli oggetti di un personaggio."""
COUNT_KEYS = (*WORLD_COUNT_KEYS, *WHO_COUNT_KEYS)
TYPE_KEYS = ("otypehere", "otyperoom", "otypeinv", "otypewear", "otypecarry")
"""Le funzioni di conteggio il cui argomento e' un tipo di oggetto (le altre un vnum)."""
NUMBER_KEYS = ("pcinzone", "pcinroom", "pcinzonenoimmo", "pcinroomnoimmo", "isweather", "isday", "ismonth", "ovnum", "objtype")
"""Funzioni sul mondo o sull'oggetto dell'evento, senza argomento: un numero o un confronto (`objtype` anche il nome; e' l'ultima)."""
CHAR_NUMBER_KEYS = ("age", "numclass", "manaprcnt", "moveprcnt", "goldbank", "isgroupnumber", "isgroupnumberhere", "nquest")
"""Funzioni su un personaggio: un numero o un confronto."""
CHAR_BOOL_KEYS = ("ischarmed", "ismounted", "isflying", "isfollow", "hashit", "washit", "ifsaves", "ismobinvis")
"""Funzioni su un personaggio: vere o false."""
CHAR_NAME_KEYS = ("hasmonoclass", "isresistant", "isimmune", "issusceptible", "isholding", "iswearing", "hasslotfilled", "hasquest")
"""Funzioni su un personaggio con un valore da cercare (classe, tipo di danno, vnum di un oggetto, posizione, quest)."""
STAT_NAMES = {"str": "strength", "int": "intelligence", "wis": "wisdom", "con": "constitution", "dex": "dexterity", "cha": "charisma"}
"""`str($n) > 15` -> `stat: {str: "> 15"}`."""
WORLD_KEYS = (*WORLD_COUNT_KEYS, *NUMBER_KEYS, "zone", "opened", "objval")
WHO_KEYS = (*WHO_COUNT_KEYS, *CHAR_NUMBER_KEYS, *CHAR_BOOL_KEYS, *CHAR_NAME_KEYS, "stat", "quest", "pvar", "lastcmd")
DIRECTIONS = {"n": 0, "nord": 0, "north": 0, "e": 1, "est": 1, "east": 1, "s": 2, "sud": 2, "south": 2, "w": 3, "o": 3, "ovest": 3, "west": 3,
              "u": 4, "su": 4, "alto": 4, "up": 4, "d": 5, "giu": 5, "basso": 5, "down": 5}
"""Le direzioni di `opened`: nome in inglese o italiano, o la sua iniziale."""
OBJECT_TYPE_ALIASES = {"arma": "WEAPON", "armatura": "ARMOR"}
"""I tipi con un nome in italiano; gli altri si scrivono col nome di `ObjectType` (`ARMOR`) o col numero."""
DAMAGE_TYPES = {"FUOCO": "FIRE", "FREDDO": "COLD", "ELETTRICITA": "LIGHTNING", "ENERGIA": "ENERGY", "VELENO": "POISON", "ACIDO": "ACID",
                "RISUCCHIO": "NEGATIVE", "SMUSSATE": "BASH", "ARMI_SMUSSATE": "BASH", "TAGLIO": "SLASH", "ARMI_DA_TAGLIO": "SLASH", "PUNTA": "PIERCE",
                "ARMI_A_PUNTA": "PIERCE", "INCANTARE": "CHARM"}
"""I tipi di danno di MUDProg (`isresistant`...) -> `ResistanceFlags`; si accettano anche i nomi di `ResistanceFlags` (`FIRE`).
Mancano `ELEMENTI`, `SILENZIO`, `SONNO`, `GAS`, `TOTALE` (nel gioco non li concede niente); `NON_MAGICO`, `+1`..`+4` e `BLOCCO` valgono per `isimmune`."""
WEAPON_IMMUNITY = ("NON_MAGICO", "+1", "+2", "+3", "+4")
"""Le immunita' alle armi: 0 solo armi magiche, 1-4 serve almeno quel bonus (`weapon_immunity` del mob)."""


@lru_cache(maxsize=1)
def _packaged_classes() -> dict[int, str]:
    """`index` -> id delle classi di serie (`definitions/classes/`): i numeri di MUDProg (0 mago, 1 chierico ... 10 psionico)."""
    return {data["index"]: cid for cid, data in load_layered([PACKAGED_DEFINITIONS], "classes", "class_id").items() if data.get("index") is not None}


def class_numbers(srv: Any) -> dict[int, str]:
    """I numeri di classe di `hasmonoclass` -> id: l'`index` delle classi caricate dal server (pacchetti ed estensioni: il Necromante, 11),
    ma un numero delle classi di serie resta loro; senza server (validate, test) solo quelle di serie."""
    classes = getattr(getattr(srv, "class_manager", None), "classes", {})
    return {**{c.index: cid for cid, c in classes.items()}, **_packaged_classes()}


def object_type_name(value: str) -> str | None:
    """Il nome di `ObjectType` per un tipo scritto come nome, alias italiano o numero (None se non esiste)."""

    key = value.strip()
    if key.isdigit():
        return next((t.name for t in ObjectType if t.value == int(key)), None)
    key = OBJECT_TYPE_ALIASES.get(key.lower(), key).upper()
    return key if key in ObjectType.__members__ else None


def damage_flag(name: str) -> Any:
    """Il `ResistanceFlags` per un tipo di danno di MUDProg o di PachiMud (None se non esiste)."""

    key = name.strip().upper().replace(" ", "_").replace("'", "").replace("À", "A")
    key = DAMAGE_TYPES.get(key, key)
    return ResistanceFlags.__members__.get(key)


def _room_of(ctx: Ctx) -> Any:
    """La stanza di chi ha il trigger (per oggetti e stanze quella del contesto)."""
    return getattr(ctx.owner, "room", None) if hasattr(ctx.owner, "is_mob") else ctx.room


def _present(room: Any) -> list[Any]:
    return list(getattr(room, "characters_present", ()))


def _worn_and_carried(who: Any) -> list[Any]:
    return [*getattr(who, "inventory", ()), *getattr(who, "equipped", {}).values()]


def _count_vnum(items: list[Any], arg: str) -> int:
    return sum(1 for o in items if str(o.vnum) == arg)


def _count_type(items: list[Any], arg: str) -> int:
    name = object_type_name(arg)
    return sum(1 for o in items if name is not None and str(o.proto.object_type).upper() == name)


def _weather(ctx: Ctx) -> Any:
    return getattr(ctx.srv, "weather", None)


def world_checks(cond: Condition, ctx: Ctx) -> bool:
    """Le funzioni sul mondo intorno a chi ha il trigger e sull'oggetto dell'evento: tutte quelle presenti nella condizione sono vere."""
    from pachimud.trigger.engine import compare, str_compare  # in funzione: rompe un ciclo di import

    room, srv = _room_of(ctx), ctx.srv
    ground = list(getattr(room, "objects_present", ()))
    here = [*ground, *(o for c in _present(room) for o in _worn_and_carried(c))]
    counters = {
        "mobexists": lambda a: sum(1 for m in getattr(srv.mob_manager, "mobs", {}).values() if str(m.vnum) == a),
        "objexists": lambda a: sum(1 for o in getattr(srv.zone_manager, "_objects_in_world", lambda: ())() if str(o.vnum) == a),
        "mobinroom": lambda a: sum(1 for c in _present(room) if c.is_mob and str(getattr(c, "vnum", "")) == a),
        "ovnumhere": lambda a: _count_vnum(here, a), "ovnumroom": lambda a: _count_vnum(ground, a), "otypehere": lambda a: _count_type(here, a),
        "ovnumherecomplete": lambda a: _count_vnum(_deep(here), a), "otyperoom": lambda a: _count_type(ground, a),
    }
    for key, count in counters.items():
        for arg, expr in (getattr(cond, key) or {}).items():
            if not compare(expr, count(str(arg))):
                return False
    zone = getattr(room, "zone", None)
    players = lambda rooms, immortals=True: sum(1 for r in rooms for c in _present(r) if not c.is_mob and (immortals or not _above_mortal(c)))  # noqa: E731
    weather, item = _weather(ctx), ctx.item
    zone_rooms = lambda: zone.rooms.values() if zone is not None else [room]  # noqa: E731
    values = {
        "pcinzone": lambda: players(zone_rooms()), "pcinroom": lambda: players([room]),
        "pcinzonenoimmo": lambda: players(zone_rooms(), False), "pcinroomnoimmo": lambda: players([room], False),
        "isweather": lambda: weather.sky if weather else None, "isday": lambda: weather.day if weather else None,
        "ismonth": lambda: weather.month if weather else None, "ovnum": lambda: item.vnum if item is not None else None,
    }
    for key, value in values.items():
        if (expr := getattr(cond, key)) is not None and ((have := value()) is None or not compare(expr, have)):
            return False
    if cond.zone is not None and not str_compare(cond.zone, str(getattr(zone, "zone_id", ""))):
        return False
    for name, wanted in (cond.opened or {}).items():
        if wanted != _is_open(room, name):
            return False
    for field_, expr in (cond.objval or {}).items():
        have = getattr(getattr(item, "proto", None), field_, None)
        if isinstance(have, bool) or not isinstance(have, int) or not compare(expr, have):
            return False
    if cond.objtype is not None:
        if item is None:
            return False
        want, have = str(cond.objtype).strip(), str(item.proto.object_type).upper()
        if want.lstrip("-").isdigit() or want[:1] in "<>=!":

            return compare(want, ObjectType[have].value)
        return object_type_name(want) == have
    return True


def _deep(items: list[Any]) -> list[Any]:
    """Gli oggetti e, dentro i contenitori, quelli che contengono."""
    return [found for o in items for found in (o, *_deep(list(getattr(o, "contents", ()))))]


def _is_open(room: Any, name: str) -> bool:
    """C'e' un'uscita in quella direzione e non e' una porta chiusa."""
    from pachimud.zone.room.enums import Direction  # in funzione: rompe un ciclo di import

    index = DIRECTIONS.get(name.strip().lower())
    ex = None if index is None or room is None else getattr(room, "exits", {}).get(Direction(index))
    return ex is not None and (ex.door_flag.name == "NONE" or ex.is_open)


def _above_mortal(who: Any) -> bool:
    from pachimud.character.saving import is_immortal  # in funzione: rompe un ciclo di import

    return is_immortal(who)


def _leader_members(who: Any) -> list[Any]:
    """Tutto il gruppo di `who`, anche chi non e' in stanza."""
    leader = who.following if getattr(who, "following", None) and who.grouped else who
    members = [leader, *leader.followers] if leader.grouped or leader is who else [who]
    return [m for m in members if m.grouped and not m.is_dead] or [who]


def _flags(who: Any, kind: str) -> Any:
    """I `ResistanceFlags` che `who` ha come resistente/immune/suscettibile (razza, prototipo del mob, oggetti e magie): come `pre_proc_dam`."""
    from pachimud.fight.immunity import resist_flags  # in funzione: rompe un ciclo di import

    return resist_flags(who, {"isresistant": "resistance", "isimmune": "immunity", "issusceptible": "vulnerability"}[kind])


def _damage_check(who: Any, kind: str, name: str) -> bool:
    """`isresistant`/`isimmune`/`issusceptible` con un tipo di danno (o, per `isimmune`, un'immunita' alle armi)."""
    from pachimud.fight.immunity import holds_immune, weapon_immunity  # in funzione: rompe un ciclo di import

    key = name.strip().upper().replace(" ", "_")
    if key in WEAPON_IMMUNITY:
        return kind == "isimmune" and weapon_immunity(who) == (0 if key == "NON_MAGICO" else int(key))
    if key == "BLOCCO":
        return kind == "isimmune" and holds_immune(who)
    flag = damage_flag(name)
    return flag is not None and flag in _flags(who, kind)


def _class_ok(who: Any, want: str) -> bool:
    """`hasmonoclass`: ha quella classe (id, numero 0-10 o `index` di una classe caricata)."""
    key = want.strip().lower()
    if key.isdigit():
        key = class_numbers(getattr(who, "srv", None)).get(int(key), "")
    return bool(key) and key in {c.lower() for c in (*who.levels, who.class_id or "")}


def who_checks(cond: Condition, who: Any, ctx: Ctx) -> list[bool]:
    """Le funzioni su un personaggio (`who`: `$n` o il mob): una verifica per ogni chiave presente nella condizione."""
    from pachimud.fight.combat import hit_or_miss  # in funzione: rompe un ciclo di import
    from pachimud.trigger.engine import compare, str_compare, vars_match  # in funzione: rompe un ciclo di import

    out: list[bool] = []
    inv, worn = list(getattr(who, "inventory", ())), list(getattr(who, "equipped", {}).values())
    for key, items in (("ovnuminv", inv), ("ovnumwear", worn), ("ovnumcarry", [*inv, *worn])):
        out += [compare(expr, _count_vnum(items, str(arg))) for arg, expr in (getattr(cond, key) or {}).items()]
    for key, items in (("otypeinv", inv), ("otypewear", worn), ("otypecarry", [*inv, *worn])):
        out += [compare(expr, _count_type(items, str(arg))) for arg, expr in (getattr(cond, key) or {}).items()]
    played = getattr(who, "age_played", getattr(who, "played", None))
    pct = lambda cur, top: cur * 100 // top if top > 0 else 0  # noqa: E731
    numbers = {
        "age": lambda: None if played is None else age_years(played) + _age_bonus(who),
        "numclass": lambda: len({*who.levels} or {who.class_id}), "manaprcnt": lambda: pct(who.mana_current, who.mana_max),
        "moveprcnt": lambda: pct(who.move_current, who.move_max), "goldbank": lambda: getattr(who, "bank_gold", 0),
        "isgroupnumber": lambda: len(_leader_members(who)),
        "isgroupnumberhere": lambda: sum(1 for m in _leader_members(who) if m.room is who.room),
        "nquest": lambda: len(_active_quests(who)),
    }
    out += [(have := value()) is not None and compare(expr, have) for key, value in numbers.items() if (expr := getattr(cond, key)) is not None]
    opponent = ctx.victim or getattr(who, "fighting", None)
    booleans = {
        "ischarmed": lambda: who.is_affected("CHARM"), "ismounted": lambda: who.is_mounted, "isflying": lambda: who.is_affected("FLYING"),
        "isfollow": lambda: getattr(who, "following", None) is not None and who.following.room is who.room,
        "hashit": lambda: opponent is not None and hit_or_miss(who, opponent),
        "washit": lambda: ctx.kind == "fightwashit" and who is ctx.holder, "ifsaves": lambda: _saves(who),
        "ismobinvis": lambda: who.is_affected("INVISIBLE"),
    }
    out += [getattr(cond, key) == value() for key, value in booleans.items() if getattr(cond, key) is not None]
    for key in ("isresistant", "isimmune", "issusceptible"):
        if (name := getattr(cond, key)) is not None:
            out.append(_damage_check(who, key, str(name)))
    if cond.hasmonoclass is not None:
        out.append(_class_ok(who, str(cond.hasmonoclass)))
    if cond.isholding is not None:
        out.append(any(str(o.vnum) == str(cond.isholding) for pos, o in who.equipped.items() if pos in (P.HOLD, P.WIELD, P.LIGHT)))
    if cond.iswearing is not None:
        out.append(_count_vnum(worn, str(cond.iswearing)) > 0)
    if cond.hasslotfilled is not None:
        out.append(str(cond.hasslotfilled).strip().upper() in {p.name for p in who.equipped})
    if cond.hasquest is not None:
        out.append(str(cond.hasquest).strip() in _active_quests(who))
    if cond.pvar is not None:
        out.append(not who.is_mob and vars_match(cond.pvar, getattr(who, "trigger_vars", {})))
    if cond.lastcmd is not None:
        out.append(str_compare(cond.lastcmd, str(getattr(who, "last_cmd", ""))))
    for short, value in (cond.stat or {}).items():
        have = getattr(who, STAT_NAMES.get(short, ""), None)
        out.append(have is not None and compare(value, have))
    if cond.quest:

        player = hasattr(who, "quests") and not who.is_mob
        out += [player and state_of(who, str(qid)) == str(want).strip().lower() for qid, want in cond.quest.items()]
    return out


def _active_quests(who: Any) -> list[str]:
    """Gli id delle quest di zona in corso di un giocatore (un mob non ne ha)."""
    return [] if who.is_mob or not hasattr(who, "quests") else list(who.quests.get("active", {}))


def _age_bonus(who: Any) -> int:
    from pachimud.character.equipment import age_bonus  # in funzione: rompe un ciclo di import

    return age_bonus(who)


def _saves(who: Any) -> bool:
    from pachimud.character.saving import saves_spell  # in funzione: rompe un ciclo di import

    return saves_spell(who, "spell")
