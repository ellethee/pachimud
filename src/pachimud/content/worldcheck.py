"""I controlli sui file delle zone di `pachimud validate`: lettura di `zone.yaml`, prototipi di stanze, mob e oggetti, reset, e i loro riferimenti.

Il rapporto e l'orchestrazione restano in `validate.py`, che chiama `check_zones`; qui c'e' tutto cio' che legge i file del mondo
(`zones/**`) e li incrocia con razze, classi e skill gia' lette. Per gli avvisi sulla geometria (uscite, raggiungibilita') vedi `zonecheck.py`."""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

from pachimud.config.loader import YamlLoader
from pachimud.content.flags import lookup, normalize, suggest
from pachimud.fight.breath import known_breaths
from pachimud.hooks import ZONE_FILES
from pachimud.mob.schema.loader_mob import LoaderMobsFile
from pachimud.object.enums import ObjectWearPosition
from pachimud.object.schema.loader_object import LoaderObjectsFile
from pachimud.quest.schema import LoaderQuestsFile
from pachimud.shop.handlers import resolve_handler as resolve_shop_handler
from pachimud.spec.catalog import catalog as spec_catalog, satisfied as spec_satisfied, status as spec_status, suggest as spec_suggest
from pachimud.transport.schema import LoaderTransportsFile
from pachimud.trigger.schema import ProgramsFile
from pachimud.zone.room.schema.loader_room import LoaderRoomsFile
from pachimud.zone.schema.loader_zone import LoaderResetFile, LoaderZone

from . import questcheck, stablecheck, style, summary, transportcheck, triggercheck, zonecheck
from .options import ValidateOptions
from .report import ERROR, WARNING, Report, _exception_issue, _schema_issues, yaml_line


def load_model(report: Report, path: Path, model: type[BaseModel]) -> Any | None:
    """Legge `path` e lo valida con `model`; un errore diventa un problema e ritorna `None`."""
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=YamlLoader)
        report.unknown_keys(path, [model], data)
        return model.model_validate(data)
    except ValidationError as exc:
        _schema_issues(report, path, exc)
    except (OSError, yaml.YAMLError) as exc:
        _exception_issue(report, path, exc)
    return None



@dataclass
class _Zone:
    """Una zona con le cartelle che la compongono (la sua e quelle di chi la estende)."""

    model: Any
    file: Path
    paths: list[Path]



def in_prototype_zone(zones: list[_Zone], vnum: int) -> bool:
    """`vnum` e' in una zona di soli prototipi (che non ha stanze)."""
    return any(z.model.prototypes_only and z.model.bottom_vnum <= vnum <= z.model.top_vnum for z in zones)



# --- zone --------------------------------------------------------------------------------------------------------------


class VirtualRooms(dict[int, Any]):
    """Le stanze lette da `validate` (vnum -> (zona, file, indice, prototipo)): `in` dice di si' anche per i vnum che un'estensione crea da se' (le celle della wild:
    predicati `fn(vnum) -> bool` in `virtual`, registrati dal controllo del file); iterandole e con `get` restano solo quelle vere."""

    def __init__(self) -> None:
        super().__init__()
        self.virtual: list[Callable[[int], bool]] = []
        self.mobs: dict[int, Any] = {}
        """I prototipi dei mob letti: servono ai controlli dei file che creano stanze."""

    def __contains__(self, vnum: object) -> bool:
        return dict.__contains__(self, vnum) or (isinstance(vnum, int) and any(is_cell(vnum) for is_cell in self.virtual))


@dataclass
class _Scan:
    """Cio' che si legge dai file delle zone: prototipi (vnum -> (zona, file, posizione, prototipo)) ed elenchi di file da controllare."""

    rooms: VirtualRooms = field(default_factory=VirtualRooms)
    mobs: dict[int, tuple[Any, Path, int]] = field(default_factory=dict)
    objects: dict[int, tuple[Any, Path, int]] = field(default_factory=dict)
    resets: list[tuple[Any, Path]] = field(default_factory=list)
    quest_files: list[tuple[Any, Path]] = field(default_factory=list)
    program_files: list[tuple[Any, Path]] = field(default_factory=list)
    transport_files: list[tuple[Any, Path]] = field(default_factory=list)
    extra_files: dict[str, list[tuple[Any, Path, Any]]] = field(default_factory=dict)
    """I file di zona registrati da estensioni (`zone_file`): prefisso -> (dati, percorso, zona)."""


def _load_zone_defs(report: Report, roots: list[Path]) -> list[_Zone]:
    """Le zone di tutti gli strati (`zone.yaml`): le disabilitate escono, `extends_zone` aggiunge cartelle alla zona estesa, a pari vnum vale l'ultima."""

    zones: dict[int, _Zone] = {}
    for root in roots:
        for zone_file in sorted((root / "zones").rglob("zone.yaml")):
            zone = load_model(report, zone_file, LoaderZone)
            if zone is None:
                continue
            if zone.enabled is False:
                zones.pop(zone.vnum, None)
                continue
            if zone.extends_zone is not None:
                if (base := zones.get(zone.extends_zone)) is None:
                    report.add(ERROR, "zone-extends-missing", f"extends_zone {zone.extends_zone}: nessuna zona con questo vnum negli strati precedenti", zone_file, yaml_line(zone_file, ("extends_zone",)))
                else:
                    base.paths.append(zone_file.parent)
                continue
            if zone.vnum in zones:
                report.add(WARNING, "zone-vnum-collision", f"la zona {zone.vnum} ('{zone.zone_id}') sostituisce quella gia' definita in {zones[zone.vnum].file}", zone_file, yaml_line(zone_file, ("vnum",)))
            zones[zone.vnum] = _Zone(zone, zone_file, [zone_file.parent])
    return list(zones.values())


def _index_zones(report: Report, items: list[_Zone]) -> None:
    """Riempie l'indice delle zone e avvisa se gli intervalli di vnum di due zone si sovrappongono."""
    index = report.index
    for z in items:
        index.zones[z.model.vnum] = z.model.zone_id
        if not z.model.prototypes_only:
            index.zone_ranges.append((z.model.bottom_vnum, z.model.top_vnum, z.model.zone_id))
    for a, b in ((a, b) for i, a in enumerate(index.zone_ranges) for b in index.zone_ranges[i + 1 :]):
        if a[0] <= b[1] and b[0] <= a[1]:
            report.add(WARNING, "zone-range-overlap", f"le zone '{a[2]}' ({a[0]}-{a[1]}) e '{b[2]}' ({b[0]}-{b[1]}) hanno vnum in comune")


def _scan_prototypes(report: Report, z: _Zone, path: Path, local: dict[str, dict[int, Path]], scan: _Scan) -> None:
    """Stanze, mob e oggetti (`room*`, `mob*`, `obj*`) di una cartella della zona; avvisa dei vnum duplicati."""

    patterns = (("room*.yaml", LoaderRoomsFile, "rooms", "stanza", scan.rooms), ("mob*.yaml", LoaderMobsFile, "mobs", "mob", scan.mobs), ("obj*.yaml", LoaderObjectsFile, "objects", "oggetto", scan.objects))
    for pattern, model, attr, kind, store in patterns:
        for file in sorted(path.rglob(pattern)):
            if z.model.prototypes_only and kind == "stanza":
                report.add(WARNING, "prototypes-only-rooms", f"la zona '{z.model.zone_id}' e' di soli prototipi: le stanze non si caricano", file)
                continue
            data = load_model(report, file, model)
            for i, proto in enumerate(getattr(data, attr, None) or []):
                if proto.vnum in local[kind]:
                    report.add(WARNING, "vnum-duplicate", f"{kind} {proto.vnum} gia' definita in {local[kind][proto.vnum]}: vale l'ultima", file, yaml_line(file, (attr, i, "vnum")))
                elif proto.vnum in store:
                    report.add(WARNING, "vnum-duplicate", f"{kind} {proto.vnum} gia' definita nella zona '{store[proto.vnum][0].zone_id}' ({store[proto.vnum][1]}): vale l'ultima", file, yaml_line(file, (attr, i, "vnum")))
                local[kind][proto.vnum] = file
                store[proto.vnum] = (z.model, file, i, proto)  # type: ignore[assignment]


def _scan_other_files(report: Report, z: _Zone, path: Path, scan: _Scan) -> None:
    """Reset, quest, trasporti, invasioni e wild di una cartella della zona, e i file che la zona non legge."""

    if not z.model.prototypes_only:
        for file in sorted(path.rglob("reset*.yaml")):
            if (data := load_model(report, file, LoaderResetFile)) is not None:
                scan.resets.append((data, file))
    for file in sorted(path.rglob("quest*.yaml")):
        if (qdata := load_model(report, file, LoaderQuestsFile)) is not None:
            scan.quest_files.append((qdata, file))
    for file in sorted(path.rglob("program*.yaml")):
        if (pdata := load_model(report, file, ProgramsFile)) is not None:
            scan.program_files.append((pdata, file))
    for file in sorted(path.rglob("transport*.yaml")):
        if (tdata := load_model(report, file, LoaderTransportsFile)) is not None:
            scan.transport_files.append((tdata, file))
    for kind in ZONE_FILES.values():
        for file in sorted(path.rglob(f"{kind.prefix}*.yaml")):
            if (xdata := load_model(report, file, kind.model)) is not None:
                scan.extra_files.setdefault(kind.prefix, []).append((xdata, file, z.model))
    for file in sorted(path.glob("*.yaml")):
        if not file.name.startswith(("room", "mob", "obj", "reset", "quest", "program", "transport", *ZONE_FILES)) and file.name != "zone.yaml":
            names = "/".join(f"{x}*" for x in ("room", "mob", "obj", "quest", "program", "reset", "transport", *ZONE_FILES))
            report.add(WARNING, "file-not-loaded", f"il nome non e' {names}/zone.yaml: la zona non lo legge", file)


def _scan_zone(report: Report, z: _Zone, scan: _Scan) -> None:
    """Legge tutte le cartelle di una zona; una zona di stanze senza stanze ne' wild e' sospetta."""
    local: dict[str, dict[int, Path]] = {"stanza": {}, "mob": {}, "oggetto": {}}
    for path in z.paths:
        _scan_prototypes(report, z, path, local, scan)
        _scan_other_files(report, z, path, scan)
    if not z.model.prototypes_only and not local["stanza"] and not any(w[2] is z.model for k in ZONE_FILES.values() if k.provides_rooms for w in scan.extra_files.get(k.prefix, [])):
        report.add(WARNING, "zone-no-rooms", f"la zona '{z.model.zone_id}' non ha stanze (room*.yaml)", z.file)


def check_zones(
    report: Report, roots: list[Path], races: Any, classes: Any, skills: Any, forms: list[dict[str, Any]], inert: bool = False, start_room: int | None = None,
    options: ValidateOptions | None = None,
) -> list[_Zone]:
    """Zone, stanze, mob, oggetti e reset: schema, vnum duplicati e riferimenti incrociati."""
    items = _load_zone_defs(report, roots)
    _index_zones(report, items)
    scan = _Scan()
    for z in items:
        _scan_zone(report, z, scan)
    rooms, mobs, objects, resets = scan.rooms, scan.mobs, scan.objects, scan.resets
    index = report.index
    index.rooms = {v: str(t[1]) for v, t in rooms.items()}
    index.mobs = {v: str(t[1]) for v, t in mobs.items()}
    index.objects = {v: str(t[1]) for v, t in objects.items()}

    rooms.mobs = mobs
    for kind in ZONE_FILES.values():
        if kind.provides_rooms and kind.check is not None:
            kind.check(report, scan.extra_files.get(kind.prefix, []), rooms)  # prima di `_check_rooms`: registra le celle come stanze
    _check_rooms(report, rooms, objects)
    _check_mobs(report, mobs, objects, rooms, races, classes, skills)
    _check_objects(report, objects, skills)
    _check_affects(report, objects, skills)
    quests = questcheck.check_quests(report, scan.quest_files, mobs, objects, rooms, classes)
    transportcheck.check_transports(report, scan.transport_files, rooms)
    for kind in ZONE_FILES.values():
        if kind.check is not None and not kind.provides_rooms:
            kind.check(report, scan.extra_files.get(kind.prefix, []), mobs, objects, rooms)
    stablecheck.check_stables(report, mobs, quests)
    programs = triggercheck.check_programs(report, scan.program_files, races, classes, {"room": rooms, "mob": mobs, "object": objects, "quest": quests or {}})
    triggercheck.check_all_triggers(report, mobs, objects, rooms, races, classes, quests, programs)
    check_flags(report, rooms, mobs, objects, inert, classes)
    check_specs(report, rooms, mobs, objects, inert)
    _check_values(report, mobs, objects)
    _check_resets(report, resets, rooms, mobs, objects)
    _check_shops(report, mobs, resets)
    zonecheck.check_exits(report, rooms, strict=inert)
    zonecheck.check_reachability(report, rooms, start_room)
    zonecheck.check_loaded(report, mobs, objects, resets, skills, forms)
    zonecheck.check_reset_limits(report, resets)
    report.summary = summary.build_summary(rooms, mobs, objects)
    style.check_style(report, rooms, mobs, objects, (options or ValidateOptions()).style)
    return items


def _check_rooms(report: Report, rooms: dict[int, Any], objects: dict[int, Any]) -> None:
    """Uscite verso stanze che esistono, chiavi che esistono, stanze dentro l'intervallo della loro zona."""
    for vnum, (zone, file, i, room) in rooms.items():
        if not zone.bottom_vnum <= vnum <= zone.top_vnum:
            report.add(WARNING, "room-out-of-range", f"stanza {vnum} fuori da {zone.bottom_vnum}-{zone.top_vnum} della zona '{zone.zone_id}': il gioco non la trova per vnum", file, yaml_line(file, ("rooms", i, "vnum")))
        if room.teleport is not None and room.teleport.room not in rooms:
            report.add(ERROR, "teleport-target-missing", f"stanza {vnum}, teletrasporto: la stanza {room.teleport.room} non esiste", file, yaml_line(file, ("rooms", i, "teleport", "room")))
        for direction, ex in room.exits.items():
            if ex.target_vnum is not None and ex.target_vnum not in rooms:
                report.add(ERROR, "exit-target-missing", f"stanza {vnum}, uscita {direction.lower()}: la stanza {ex.target_vnum} non esiste", file, yaml_line(file, ("rooms", i, "exits", direction.lower(), "target_vnum")))
            if ex.key_vnum not in (None, -1) and ex.key_vnum not in objects:
                report.add(WARNING, "key-missing", f"stanza {vnum}, uscita {direction.lower()}: la chiave {ex.key_vnum} non e' un oggetto definito", file, yaml_line(file, ("rooms", i, "exits", direction.lower(), "key_vnum")))


def _check_mobs(report: Report, mobs: dict[int, Any], objects: dict[int, Any], rooms: dict[int, Any], races: Any, classes: Any, skills: Any) -> None:
    """Razza, classe, maestro e negozio di ogni mob."""
    for vnum, (_zone, file, i, mob) in mobs.items():
        where = f"mob {vnum}"

        def at(*key: Any) -> int | None:
            """Riga nel YAML del mob (chiave `key`) per la segnalazione."""
            return yaml_line(file, ("mobs", i, *key))

        if mob.race_id and mob.race_id not in races:
            report.add(ERROR, "race-unknown", f"{where}: la razza '{mob.race_id}' non esiste", file, at("race_id"))
        if mob.class_id and mob.class_id not in classes:
            report.add(ERROR, "class-unknown", f"{where}: la classe '{mob.class_id}' non esiste", file, at("class_id"))
        for cid in mob.teaches_class_ids or []:
            if cid not in classes:
                report.add(ERROR, "class-unknown", f"{where}: teaches_class_ids nomina la classe '{cid}', che non esiste", file, at("teaches_class_ids"))
        for sid in [*(mob.teaches_skill_ids or []), *([mob.debuff_skill_id] if mob.debuff_skill_id else [])]:
            if sid not in skills:
                report.add(ERROR, "skill-unknown", f"{where}: la skill '{sid}' non esiste", file, at("teaches_skill_ids"))
        for name in mob.breath:
            if name not in known_breaths():
                report.add(ERROR, "breath-unknown", f"{where}: il soffio '{name}' non e' registrato", file, at("breath"))
        if mob.shop is not None:
            _check_mob_shop(report, where, mob.shop, file, at, objects, rooms)


def _check_mob_shop(report: Report, where: str, shop: Any, file: Path, at: Callable[..., int | None], objects: dict[int, Any], rooms: dict[int, Any]) -> None:
    """Oggetti in vendita, stanza e handler del negozio di un mob."""
    for ovnum in shop.produces:
        if ovnum not in objects:
            report.add(ERROR, "shop-object-missing", f"{where}: il negozio vende l'oggetto {ovnum}, che non esiste", file, at("shop", "produces"))
    if shop.room is not None and shop.room not in rooms:
        report.add(ERROR, "shop-room-missing", f"{where}: la stanza del negozio {shop.room} non esiste", file, at("shop", "room"))
    if shop.handler and resolve_shop_handler(shop.handler) is None:
        report.add(ERROR, "handler-missing", f"{where}: l'handler del negozio '{shop.handler}' non esiste", file, at("shop", "handler"))


_ITEM_KIND = {"POTION": "potion", "SCROLL": "scroll", "WAND": "wand", "STAFF": "staff"}
"""Il tipo di oggetto -> il nome usato in `item_types` di una skill."""


def _check_objects(report: Report, objects: dict[int, Any], skills: Any) -> None:
    """Gli incantesimi di pergamene, pozioni e bacchette esistono e, se la skill ha `item_types`, sono ammessi in quel tipo."""
    for vnum, (_zone, file, i, obj) in objects.items():
        names = [*getattr(obj, "spells", []), *([obj.spell] if getattr(obj, "spell", None) else [])]
        kind = _ITEM_KIND.get(str(getattr(obj, "object_type", "")).upper())
        for name in names:
            skill = skills.get(name) or skills.get(name.replace(" ", "_"))
            if skill is None:
                report.add(ERROR, "skill-unknown", f"oggetto {vnum}: l'incantesimo '{name}' non esiste", file, yaml_line(file, ("objects", i, "spells")))
            elif kind and skill.item_types is not None and kind not in skill.item_types:
                report.add(WARNING, "item-spell-not-allowed", f"oggetto {vnum}: l'incantesimo '{name}' non puo' stare in un oggetto {obj.object_type} "
                           f"(ammessi: {', '.join(skill.item_types) or 'nessuno'})", file, yaml_line(file, ("objects", i, "spells")))


def _check_affects(report: Report, objects: dict[int, Any], skills: Any) -> None:
    """Ogni chiave di `affects` di un oggetto e' un `APPLY_*` che il gioco legge (`tables/equipment.yaml`: `stat_apply`, `skill_apply`,
    `other_apply`) o `WEAPON_SPELL:`/`EAT_SPELL:` con una magia che esiste; il prefisso `APPLY_` e le maiuscole sono facoltativi."""
    from pachimud.character.equipment import OTHER_APPLY, SKILL_APPLY, STAT_APPLY

    known = {*STAT_APPLY, *SKILL_APPLY, *OTHER_APPLY}
    for vnum, (_zone, file, i, obj) in objects.items():
        for raw in obj.affects:
            key = raw.upper().removeprefix("APPLY_")
            where = yaml_line(file, ("objects", i, "affects", raw))
            prefix, _, spell = key.partition(":")
            if prefix in ("WEAPON_SPELL", "EAT_SPELL"):
                if skills.get(spell.lower()) is None:
                    report.add(WARNING, "skill-unknown", f"oggetto {vnum}: {prefix} nomina la magia '{spell.lower()}', che non esiste", file, where)
            elif key not in known:
                hint = f" (intendevi {s[0]}?)" if (s := difflib.get_close_matches(key, sorted(known), 1, 0.7)) else ""
                report.add(WARNING, "affect-unknown", f"oggetto {vnum}: l'effetto '{raw}' non lo legge nessuno{hint}", file, where)


def check_flags(report: Report, rooms: dict[int, Any], mobs: dict[int, Any], objects: dict[int, Any], inert: bool, classes: Any = ()) -> None:
    """I flag di stanze, mob e oggetti sono nel catalogo (`tables/flags.yaml`, `content/flags.py`); con `inert` anche quelli che il gioco non legge.
    Per gli oggetti vale anche `ANTI_<ID CLASSE>` per ogni classe definita (anche dei pacchetti)."""

    class_ids = {c.lower() for c in classes}
    unused: dict[tuple[str, str, str], tuple[int, int | None]] = {}  # (file, tipo, flag) -> (quanti, riga del primo)

    def check(kind: str, label: str, file: Path, key: tuple[Any, ...], flags: list[str]) -> None:
        for j, flag in enumerate(flags):
            if kind == "object_extra" and normalize(flag).startswith("ANTI_") and normalize(flag)[5:].lower() in class_ids:
                continue
            if (info := lookup(kind, flag)) is None:
                hint = f" (intendevi {s}?)" if (s := suggest(kind, flag)) else ""
                report.add(WARNING, "flag-unknown", f"{label}: il flag '{flag}' non esiste{hint}", file, yaml_line(file, (*key, j)))
            elif inert and not info.implemented:
                count, first = unused.get((str(file), kind, info.name), (0, None))
                unused[(str(file), kind, info.name)] = (count + 1, first or yaml_line(file, (*key, j)))

    for vnum, (_zone, file, i, room) in rooms.items():
        check("room", f"stanza {vnum}", file, ("rooms", i, "flags"), room.flags)
    for vnum, (_zone, file, i, mob) in mobs.items():
        check("mob", f"mob {vnum}", file, ("mobs", i, "flags"), mob.flags)
    for vnum, (_zone, file, i, obj) in objects.items():
        check("object_extra", f"oggetto {vnum}", file, ("objects", i, "extra_flags"), obj.extra_flags)
        check("object_wear", f"oggetto {vnum}", file, ("objects", i, "wear_flags"), obj.wear_flags)
    names = {"room": "stanze", "mob": "mob", "object_extra": "oggetti", "object_wear": "oggetti"}
    for (file, kind, name), (count, first) in sorted(unused.items()):
        report.add(WARNING, "flag-inert", f"il flag {name} ({count} {names[kind]}) e' valido ma il gioco non lo legge ancora", file, first)


def check_specs(report: Report, rooms: dict[int, Any], mobs: dict[int, Any], objects: dict[int, Any], inert: bool) -> None:
    """Il campo `spec:` di mob, oggetti e stanze: nome del catalogo o registrato (`spec-unknown`), campo che l'alias richiede
    (`spec-field-missing`) e, con `inert`, spec riservata senza comportamento (`spec-inert`, una riga per file e spec)."""
    unused: dict[tuple[str, str, str], tuple[int, int | None]] = {}  # (file, tipo, spec) -> (quanti, riga della prima)
    for kind, table, label, group in (("room", rooms, "stanza", "rooms"), ("mob", mobs, "mob", "mobs"), ("object", objects, "oggetto", "objects")):
        for vnum, (_zone, file, i, proto) in table.items():
            name = getattr(proto, "spec", None)
            if not name:
                continue
            line = yaml_line(file, (group, i, "spec"))
            if (state := spec_status(kind, name)) is None:
                hint = f" (intendevi {s}?)" if (s := spec_suggest(kind, name)) else ""
                report.add(ERROR, "spec-unknown", f"{label} {vnum}: la spec '{name}' non esiste{hint}", file, line)
            elif state == "alias" and (requires := spec_catalog(kind)[name].requires) and not spec_satisfied(proto, requires):
                report.add(WARNING, "spec-field-missing", f"{label} {vnum}: la spec '{name}' richiede {' o '.join(requires)}", file, line)
            elif state == "inert" and inert:
                count, first = unused.get((str(file), kind, name), (0, None))
                unused[(str(file), kind, name)] = (count + 1, first or line)
    for (file, kind, name), (count, first) in sorted(unused.items()):
        report.add(WARNING, "spec-inert", f"la spec {kind} {name} ({count}) e' un nome riservato che il gioco non esegue ancora", file, first)


def _check_values(report: Report, mobs: dict[int, Any], objects: dict[int, Any]) -> None:
    """Valori fuori scala di mob e oggetti (livello 1-70, allineamento, thac0, CA, dadi, peso, costo): avvisi, il gioco li carica comunque."""

    def dice(vnum: int, file: Path, i: int, key: str, text: str) -> None:
        match = re.match(r"^\s*(-?\d+)d(-?\d+)\+?(-?\d+)\s*$", text)
        if match and (int(match[1]) < 1 or int(match[2]) < 1 or int(match[1]) > 200 or int(match[2]) > 1000):
            report.add(WARNING, "value-range", f"mob {vnum}: {key} '{text}' fuori scala (dadi 1-200 per 1-1000 facce)", file, yaml_line(file, ("mobs", i, key)))

    for vnum, (_zone, file, i, mob) in mobs.items():
        for key, value, low, high in (
            ("level", mob.level, 1, 70), ("alignment", mob.alignment, -1000, 1000), ("thac0", mob.thac0, -20, 30),
            ("armor_class", mob.armor_class, -100, 100), ("attacks", mob.attacks, 1, 20),
        ):  # fmt: skip
            if not low <= value <= high:
                report.add(WARNING, "value-range", f"mob {vnum}: {key} {value} fuori da {low}..{high}", file, yaml_line(file, ("mobs", i, key)))
        dice(vnum, file, i, "hp_dice", mob.hp_dice)
        dice(vnum, file, i, "damage_dice", mob.damage_dice)
    for vnum, (_zone, file, i, obj) in objects.items():
        if not 0 <= obj.weight <= 9999:
            report.add(WARNING, "value-range", f"oggetto {vnum}: weight {obj.weight} fuori da 0..9999", file, yaml_line(file, ("objects", i, "weight")))
        if obj.cost < 0:  # rent -1 = non affittabile
            report.add(WARNING, "value-range", f"oggetto {vnum}: cost non puo' essere negativo", file, yaml_line(file, ("objects", i, "cost")))


def _check_shops(report: Report, mobs: dict[int, Any], resets: list[tuple[Any, Path]]) -> None:
    """Limiti dei negozi (5 merci e 5 tipi, orari 0-28), guadagno comprando e rivendendo e negoziante nella stanza del negozio."""
    placed: dict[int, set[int]] = {}
    for data, _file in resets:
        for r in data.resets.mobs:
            placed.setdefault(r.mob_vnum, set()).add(r.room_vnum)
    for vnum, (_zone, file, i, mob) in mobs.items():
        if (shop := mob.shop) is None:
            continue

        def at(*key: Any) -> int | None:
            """Riga nel YAML del negozio del mob (chiave `key`) per la segnalazione."""
            return yaml_line(file, ("mobs", i, "shop", *key))

        where = f"mob {vnum}"
        if len(shop.produces) > 5:
            report.add(WARNING, "shop-limit", f"{where}: il negozio vende {len(shop.produces)} merci, il massimo e' 5", file, at("produces"))
        if len(shop.trades) > 5:
            report.add(WARNING, "shop-limit", f"{where}: il negozio compra {len(shop.trades)} tipi, il massimo e' 5", file, at("trades"))
        for key in ("open1", "close1", "open2", "close2"):
            if not 0 <= getattr(shop, key) <= 28:
                report.add(WARNING, "shop-hours", f"{where}: {key} {getattr(shop, key)} fuori da 0..28", file, at(key))
        if shop.close1 < shop.open1 or (shop.close2 and shop.close2 < shop.open2):
            report.add(WARNING, "shop-hours", f"{where}: un orario di chiusura precede quello di apertura", file, at("close1"))
        if shop.profit_sell > shop.profit_buy:
            report.add(WARNING, "shop-arbitrage", f"{where}: profit_sell {shop.profit_sell} > profit_buy {shop.profit_buy}: comprando e rivendendo si guadagna", file, at("profit_sell"))
        if shop.room is not None and vnum in placed and shop.room not in placed[vnum]:
            report.add(WARNING, "shop-keeper-room", f"{where}: il negoziante e' caricato nelle stanze {sorted(placed[vnum])} ma il negozio e' nella {shop.room}: non vende mai", file, at("room"))


def _check_resets(report: Report, resets: list[tuple[Any, Path]], rooms: dict[int, Any], mobs: dict[int, Any], objects: dict[int, Any]) -> None:
    """Ogni reset nomina mob, oggetti e stanze che esistono."""

    def contents(items: Any, file: Path, where: str, key: tuple[Any, ...]) -> None:
        for j, item in enumerate(items):
            if item.obj_vnum not in objects:
                report.add(ERROR, "object-missing", f"{where}: l'oggetto {item.obj_vnum} non esiste", file, yaml_line(file, (*key, j, "obj_vnum")))
            if wear := getattr(item, "wear_slot", None):
                if wear.upper() not in ObjectWearPosition.__members__:
                    report.add(ERROR, "wear-slot-invalid", f"{where}: wear_slot '{wear}' sconosciuto", file, yaml_line(file, (*key, j, "wear_slot")))
            contents(item.contains, file, where, (*key, j, "contains"))

    for data, file in resets:
        for i, r in enumerate(data.resets.mobs):
            if r.mob_vnum not in mobs:
                report.add(ERROR, "mob-missing", f"reset: il mob {r.mob_vnum} non esiste", file, yaml_line(file, ("resets", "mobs", i, "mob_vnum")))
            if r.room_vnum not in rooms:
                report.add(ERROR, "room-missing", f"reset del mob {r.mob_vnum}: la stanza {r.room_vnum} non esiste", file, yaml_line(file, ("resets", "mobs", i, "room_vnum")))
            contents(r.inventory, file, f"reset del mob {r.mob_vnum}", ("resets", "mobs", i, "inventory"))
        for i, r in enumerate(data.resets.objects):
            if r.obj_vnum not in objects:
                report.add(ERROR, "object-missing", f"reset: l'oggetto {r.obj_vnum} non esiste", file, yaml_line(file, ("resets", "objects", i, "obj_vnum")))
            if r.room_vnum not in rooms:
                report.add(ERROR, "room-missing", f"reset dell'oggetto {r.obj_vnum}: la stanza {r.room_vnum} non esiste", file, yaml_line(file, ("resets", "objects", i, "room_vnum")))
            contents(r.contains, file, f"reset dell'oggetto {r.obj_vnum}", ("resets", "objects", i, "contains"))
        for i, r in enumerate(data.resets.doors):
            if r.room_vnum not in rooms:
                report.add(ERROR, "room-missing", f"reset di porta: la stanza {r.room_vnum} non esiste", file, yaml_line(file, ("resets", "doors", i, "room_vnum")))
            elif r.direction.upper() not in rooms[r.room_vnum][3].exits:
                report.add(WARNING, "door-exit-missing", f"reset di porta: la stanza {r.room_vnum} non ha l'uscita {r.direction.lower()}", file, yaml_line(file, ("resets", "doors", i)))
