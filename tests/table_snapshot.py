"""Fotografia dei cataloghi di dati del nucleo, per provare che spostarli nei YAML di `definitions/tables/` non cambia nulla (F11.12 punto 3).

Si lancia come script (`python tests/table_snapshot.py`) in un processo a parte, con le estensioni di `pachimud.yaml.example` (le spec che
registrano contano nello stato). Scrive su stdout un JSON con una sezione per catalogo, i valori e il comportamento che ne deriva:

- `flags`: il catalogo intero (`flags.json`), cosa risolvono `lookup`, `suggest`, `canonical_flag` e i flag dei mob per ogni nome, alias e
  variante (minuscole, `-`, refusi), e l'esito di `validate` sui flag;
- `objectives`: gli obiettivi nell'ordine, gli indici per id e per grandezza, `tracked` e i livelli intorno al traguardo;
- `specs`: il catalogo (`specs.json`), i soffi, lo stato e i requisiti di ogni spec, `suggest` e l'esito di `validate` sulle spec;
- `equipment`: le tabelle di `wear`/`equipment`, lo slot scelto per ogni combinazione di flag, le parole di `wear <oggetto> <dove>`
  (anche abbreviate), le restrizioni di classe, l'effetto degli `APPLY_*` e la maschera delle immunita';
- `attacks`: tipi d'attacco, punti colpiti, livelli di danno e i messaggi di colpo veri (it, en) per ogni livello e tipo d'attacco;
- `classes`: la classe che `hasmonoclass` riconosce per ogni numero, con e senza il gestore delle classi, e l'esito di `validate`."""

import json
import logging
import random
import sys
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from command_snapshot import extensions_of_example  # noqa: E402

FAKE = Path("/nessuno/x.yaml")
"""Il file dei contenuti finti: non esiste, quindi `validate` non trova le righe."""


def _issues(report: Any) -> list[list[Any]]:
    """I problemi di un rapporto di `validate`, in ordine."""
    return sorted([i.level, i.code, i.message] for i in report.issues)


def flags() -> dict[str, Any]:
    """Catalogo dei flag e risoluzione di nomi, alias e refusi."""
    from pachimud.content import validate, worldcheck
    from pachimud.content.flags import KINDS, catalog, catalog_dict, lookup, suggest
    from pachimud.mob.behavior import _canonical
    from pachimud.zone.room.flag_helpers import canonical_flag

    words = {kind: sorted({v for f in catalog(kind).values() for n in (f.name, *f.aliases)
                           for v in (n, n.lower(), n.lower().replace("_", "-"), n[:-1], n + "X", n.replace("_", " "))}) for kind in KINDS}
    words["mob"] += ["SENTNEL", "AGGRESIVE"]
    words["room"] += ["NOMAGIK", "INDOOR"]
    classes = ["mage", "cleric", "warrior", "thief", "druid", "monk", "barbarian", "sorcerer", "paladin", "ranger", "psi", "bardo"]
    report = validate.Report()
    rooms = {i: (None, FAKE, i, NS(flags=[w])) for i, w in enumerate(words["room"])}
    mobs = {i: (None, FAKE, i, NS(flags=[w])) for i, w in enumerate(words["mob"])}
    objects = {i: (None, FAKE, i, NS(extra_flags=[w], wear_flags=[])) for i, w in enumerate([*words["object_extra"], "ANTI_BARDO", "ANTI_NESSUNO"])}
    objects |= {10_000 + i: (None, FAKE, i, NS(extra_flags=[], wear_flags=[w])) for i, w in enumerate(words["object_wear"])}
    worldcheck.check_flags(report, rooms, mobs, objects, True, classes)
    return {
        "catalog": catalog_dict(),
        "lookup": {k: {w: getattr(lookup(k, w), "name", None) for w in ws} for k, ws in words.items()},
        "suggest": {k: {w: suggest(k, w) for w in ws} for k, ws in words.items()},
        "canonical": {w: canonical_flag(w) for ws in words.values() for w in ws},
        "mob_canonical": {k: sorted(_canonical(k, tuple(ws))) for k, ws in words.items() if k in ("room", "mob")},
        "validate": _issues(report),
    }


def objectives() -> dict[str, Any]:
    """Gli obiettivi di profilo."""
    from pachimud.objectives import service
    from pachimud.objectives.catalog import BY_COUNTER, BY_ID, OBJECTIVES

    return {
        "objectives": [asdict(o) for o in OBJECTIVES],
        "by_id": {k: asdict(v) for k, v in BY_ID.items()},
        "by_counter": {k: [o.id for o in v] for k, v in BY_COUNTER.items()},
        "tracked": [o.id for o in service.tracked()],
        "levels": {o.id: [service.level(o, v) for v in (0, 1, (o.target or 2) - 1, o.target or 0, (o.target or 0) + 1)] for o in OBJECTIVES},
    }


def specs() -> dict[str, Any]:
    """Il catalogo delle spec_proc."""
    import importlib

    from pachimud.content import validate, worldcheck

    spec = importlib.import_module("pachimud.spec.catalog")  # `pachimud.spec.catalog` e' anche il nome di una funzione del pacchetto

    names = {kind: [*spec.catalog(kind), "inventata", "maestro_nessuno", "soffio_acid"] for kind in spec.KINDS}
    protos: list[Any] = [NS(), NS(shop={"x": 1}, receptionist=True, postmaster=True, stable=[1], teaches_class_ids=["mage"]),
                         NS(flags=["guildmaster", "bank"]), NS(flags=["BANK"], object_type="BOARD"), NS(object_type="board")]
    report = validate.Report()
    tables: dict[str, dict[int, Any]] = {"room": {}, "mob": {}, "object": {}}
    for kind, ns in names.items():
        for n in ns:
            for p in protos:
                tables[kind][len(tables[kind])] = (None, FAKE, 0, NS(**vars(p), spec=n))
    worldcheck.check_specs(report, tables["room"], tables["mob"], tables["object"], True)
    return {
        "catalog": spec.catalog_dict(),
        "breath": dict(spec.BREATH_ALIASES),
        "status": {kind: {n: spec.status(kind, n) for n in ns} for kind, ns in names.items()},
        "requires": {kind: {n: list(i.requires) for n, i in spec.catalog(kind).items()} for kind in spec.KINDS},
        "satisfied": {kind: {n: [spec.satisfied(p, i.requires) for p in protos] for n, i in spec.catalog(kind).items()} for kind in spec.KINDS},
        "suggest": {kind: {n: spec.suggest(kind, n[:-1]) for n in ns} for kind, ns in names.items()},
        "validate": _issues(report),
    }


def _item(wear: list[str] = (), extra: list[str] = (), kind: str = "ARMOR", affects: dict[str, int] | None = None) -> Any:  # type: ignore[assignment]
    """Un oggetto finto con i flag dati."""
    return NS(extra_flags=list(extra), proto=NS(wear_flags=list(wear), object_type=kind, clan_id=None, min_level=None, max_level=None),
              owner=None, has_extra=lambda f: f in extra, affects=affects or {}, weight=1)


def _stock_classes() -> dict[str, Any]:
    """Le classi di serie per id, come le ha il server (le regole delle classi stanno nei loro dati)."""
    from pachimud.character.classes.base_class import BaseClass
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.packs.classic import definitions_path

    return {p.stem: BaseClass.load_from_yaml(p) for root in (PACKAGED_DEFINITIONS, *definitions_path) for p in sorted((root / "classes").glob("*.yaml"))}


def _creature(levels: dict[str, int]) -> Any:
    """Una creatura finta (non un `Character`: niente immortali) con i punteggi e i massimi che gli `APPLY_*` toccano."""
    from pachimud.character.enums import Sex

    classes = _stock_classes()
    return NS(levels=levels, class_defs={c: classes[c] for c in levels if c in classes}, srv=NS(class_manager=NS(classes=classes)),
              level=10, sex=Sex.MALE, name="ugo", alignment=0, strength=12, dexterity=12, constitution=12, intelligence=12,
              wisdom=12, charisma=12, hit_points_max=100, mana_max=100, move_max=100, hit_points_current=100, mana_current=100, move_current=100,
              height=170, weight=150, skill_percentages={}, affect_mods={}, race_def=NS(max_stats=NS(strength=18, dexterity=0, constitution=0,
              intelligence=0, wisdom=0, charisma=0)))


def equipment() -> dict[str, Any]:
    """Le tabelle di `wear`/`equipment` e quello che ne deriva."""
    from pachimud.character import equipment as eq
    from pachimud.character.race.enums import ResistanceFlags
    from pachimud.object.enums import ObjectWearPosition as P

    wear = ["TAKE", *eq.KEYWORDS.values(), "WAISTE", "EARS", "EYES", "waist", "ear-x", "LIGHT", "BACK"]
    combos = [[a] for a in wear] + [[a, b] for i, a in enumerate(wear) for b in wear[i + 1:]]
    chosen = {}
    for combo in combos:
        for kind in ("ARMOR", "CONTAINER"):
            for allow in (True, False):
                chosen["|".join([*combo, kind, str(allow)])] = eq.choose_flag(_item(combo, kind=kind), allow)
    words = sorted({k[:i] for k in eq.KEYWORDS for i in range(1, len(k) + 1)} | {"x", "light", "eye"})
    classes = ["mage", "cleric", "warrior", "thief", "druid", "monk", "barbarian", "sorcerer", "paladin", "ranger", "psi", "bardo"]
    extras = ["ANTI_MAGE", "ANTI_FIGHTER", "ANTI_WARRIOR", "ANTI_PSIONIST", "ANTI_PSI", "ANTI_BARDO", "ONLY_CLASS", "GLOW", "HUM", "MAGIC", "BLESS",
              "NODROP", "NO_DROP", "ANTI_MEN", "ANTI_WOMEN", "INVISIBLE"]
    extra_combos = [[e] for e in extras] + [["ONLY_CLASS", e] for e in extras if e != "ONLY_CLASS"] + [["ANTI_MAGE", "ANTI_CLERIC"]]
    restrictions = {f"{c}|{'|'.join(x)}": eq.restriction(_creature({c: 10}), _item(extra=x)) for c in classes for x in extra_combos}
    restrictions |= {f"mage+cleric|{'|'.join(x)}": eq.restriction(_creature({"mage": 10, "cleric": 10}), _item(extra=x)) for x in extra_combos}
    applies = {}
    keys = [*eq.STAT_APPLY, *eq.SKILL_APPLY, "AGE", "SEX", "IMMUNE", "SUSC", "M_IMMUNE", "FOO", "AC", "HITROLL"]
    for key in [*keys, *(f"APPLY_{k}" for k in keys)]:
        for value in (-500, 3, 9):
            ch = _creature({"warrior": 10})
            value = 511 if key.endswith(("IMMUNE", "SUSC")) and value == 9 else value
            eq.apply_item(ch, P.BODY, _item(affects={key: value}))
            after = {k: v for k, v in vars(ch).items() if isinstance(v, (int, dict)) and k not in ("levels", "class_defs")}
            eq.unapply_item(ch, P.BODY)
            back = {k: v for k, v in vars(ch).items() if isinstance(v, (int, dict)) and k not in ("levels", "class_defs")}
            applies[f"{key}={value}"] = [json.loads(json.dumps(after, default=int)), json.loads(json.dumps(back, default=int))]
    return {
        "keywords": dict(eq.KEYWORDS),
        "chain": list(eq.CHAIN),
        "slots": {k: [p.name for p in v] for k, v in eq.SLOTS.items()},
        "show_order": [p.name for p in eq.SHOW_ORDER],
        "armor_factor": {p.name: v for p, v in eq.ARMOR_FACTOR.items()},
        "stat_apply": dict(eq.STAT_APPLY),
        "skill_apply": dict(eq.SKILL_APPLY),
        "stat_names": list(eq.STAT_NAMES),
        "flags": {"|".join(c): sorted(eq.flags(_item(c))) for c in [[w] for w in wear]},
        "flags_extra": {e: sorted(eq.flags(_item(extra=[e]), extra=True)) for e in [*extras, "waiste", "EARS"]},
        "choose_flag": chosen,
        "keyword_words": {w: next((f for k, f in eq.KEYWORDS.items() if k.startswith(w)), None) for w in words},
        "restriction": restrictions,
        "anti_barbarian": {e: eq.anti_barbarian(_item(extra=[e])) for e in extras},
        "applies": applies,
        "immunity_mask": {b: ResistanceFlags(eq._resistance_mask(b)).value for b in [*range(0, 1024), 2048, 4096]},
    }


def _weapon(weapon_type: int | None) -> Any:
    """Un'arma finta di tipo `weapon_type` (`None`: niente arma)."""
    return NS(proto=NS(weapon_type=weapon_type)) if weapon_type is not None else None


def _no_type() -> Any:
    """Un'arma finta senza `weapon_type`."""
    return NS(proto=NS())


def attacks() -> dict[str, Any]:
    """Tipi d'attacco, punti colpiti, livelli di danno e i messaggi di colpo veri."""
    from pachimud.character.enums import Sex
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.fight import messages
    from pachimud.i18n.translator import Translator

    tr = Translator.load([PACKAGED_DEFINITIONS / "locales"], "en")
    messages.seen_as = lambda viewer, actor: actor.name  # il nome, senza luce ne' invisibilita'
    out: dict[str, list[str]] = {}
    for lang in ("it", "en"):
        heard: list[list[str]] = [[], [], []]
        room = NS(characters_present=[])
        people: list[Any] = [NS(name=n, gender=g, room=room, t=lambda key, _l=lang, **kw: tr.t(key, _l, **kw), message=heard[i].append)
                  for i, (n, g) in enumerate((("Ugo", Sex.MALE), ("Ada", Sex.FEMALE), ("Eva", Sex.FEMALE)))]
        room.characters_present = people
        for attack in ["hit", *messages.ATTACKS.values()]:
            for dam in (0, 1, 2, 3, 4, 5, 10, 11, 15, 16, 25, 26, 35, 36, 45, 46, 200):
                random.seed(dam)
                for victim_gender in (Sex.MALE, Sex.FEMALE):
                    people[1].gender = victim_gender
                    messages.send(people[0], people[1], dam, attack)
        out[lang] = [line for lines in heard for line in lines]
    random.seed(7)
    return {
        "attacks": {str(k): v for k, v in messages.ATTACKS.items()},
        "attack_name": {str(w): messages.attack_name(_weapon(w)) for w in [None, -1, *range(0, 20)]},
        "attack_name_no_type": messages.attack_name(_no_type()),
        "locations": list(messages.LOCATIONS),
        "levels": {str(d): messages.level(d) for d in range(-5, 80)},
        "hit_locations": [messages.hit_location() for _ in range(500)],
        "messages": out,
    }


def classes() -> dict[str, Any]:
    """`hasmonoclass` con un numero o un id, con e senza il gestore delle classi del server; l'esito di `validate`."""
    from pachimud.content import triggercheck, validate
    from pachimud.trigger import functions as fn
    from pachimud.trigger.schema import Condition

    values = [*map(str, range(0, 14)), "mage", "Psi", "necromancer", "bardo", "nessuna", " 3 "]
    loaded = {c: NS(index=i) for i, c in enumerate(["mage", "cleric", "warrior", "thief", "druid", "monk", "barbarian", "sorcerer", "paladin",
                                                     "ranger", "psi", "necromancer"])}
    out: dict[str, Any] = {}
    for label, srv in (("no_srv", None), ("srv", NS(class_manager=NS(classes=loaded))), ("srv_empty", NS(class_manager=NS(classes={})))):
        for cls in ("mage", "psi", "necromancer", "thief"):
            who = NS(srv=srv, levels={cls: 1}, class_id=cls)
            out[f"{label}|{cls}"] = {v: fn._class_ok(who, v) for v in values}
    found = []
    for v in values:
        report = validate.Report()
        fn_check = Condition.model_validate({"hasmonoclass": v})
        triggercheck._fn_names(report, "x", fn_check, FAKE, lambda *k: None, (), {"thief": 1, "bardo": 1}, lambda *a: None)
        found.append([v, _issues(report)])
    out["validate"] = found
    return out


def snapshot() -> dict[str, Any]:
    """Tutte le sezioni, con le estensioni dell'esempio caricate."""
    logging.disable(logging.CRITICAL)
    from pachimud.command import discover_commands
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.config.tables import apply_tables
    from pachimud.extensions import definitions_paths, load_extensions

    discover_commands()
    load_extensions(extensions_of_example())
    apply_tables([PACKAGED_DEFINITIONS, *definitions_paths(extensions_of_example())])  # spec e numeri di gioco delle estensioni, come il server
    return {"flags": flags(), "objectives": objectives(), "specs": specs(), "equipment": equipment(), "attacks": attacks(), "classes": classes()}


if __name__ == "__main__":
    json.dump(snapshot(), sys.stdout, ensure_ascii=False, sort_keys=True, indent=0)
