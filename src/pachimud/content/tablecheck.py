"""Controlli di `pachimud validate` sui cataloghi di `definitions/tables/` (flag, obiettivi, spec_proc, equipaggiamento, tipi d'attacco;
`config/tables.py`, `docs/contenuti.md`).

Ogni file di ogni strato: sintassi (`yaml-syntax`), forma (`table-invalid`: atteso `sezione: ...`), chiavi sconosciute (`unknown-key`) e
schema (`schema`), con la riga. Sul catalogo fuso dagli strati, con il file e la riga dello strato che ha scritto la voce per ultimo:

- flag: `flag-alias-duplicate` (errore: lo stesso alias su due flag dello stesso tipo, o un alias che e' il nome di un altro flag),
  `flag-implies-unknown` (errore: `implies` nomina un flag di stanza che non c'e', o sta su un flag che non e' di stanza),
  `flag-description-missing` (avviso: manca la descrizione in una lingua dei cataloghi);
- obiettivi: `catalog-missing` (avviso: mancano nome o descrizione, `objectives.items.<id>.name`/`.desc`, in una lingua);
- spec: `breath-unknown` (errore: soffio non registrato), `spec-requires-unknown` (errore: `flag:X` o `type:X` che non esiste),
  `spec-description-missing` (avviso);
- equipaggiamento: `equipment-flag-unknown` (errore: un flag che il catalogo dei flag non ha), `equipment-slot-missing` (errore: un flag
  di `keywords` o `chain` senza posizioni in `slots`), `table-duplicate` (errore: voce ripetuta in `chain`, `show_order`...),
  `class-unknown` e `skill-unknown` (avvisi: `anti_classes` e `skill_apply` nominano classi o abilita' che non ci sono);
- tipi d'attacco: `table-invalid` (errore: soglie non crescenti, `favoured` fuori da `locations`), `table-duplicate`, `catalog-missing`
  (avviso: manca il testo `fight.attack.<tipo>.*`, `fight.hitloc.<punto>` o `fight.dam.<livello>.*` in una lingua)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import reduce
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from pachimud.config import tables
from pachimud.config.layers import deep_merge
from .report import ERROR, Report, WARNING, _exception_issue, _schema_issues, yaml_line
from pachimud.object.enums import ObjectType



@dataclass
class Where:
    """Gli strati letti di un catalogo: trova il file (e la riga) che ha scritto una voce per ultimo."""

    layers: list[tuple[Path, dict[str, Any]]]

    def __call__(self, section: str, key: Any = None) -> tuple[Path | None, int | None]:
        """Il file e la riga di `section` (e della voce `key`, se data) nell'ultimo strato che la scrive (anche come `+section`)."""

        for path, data in reversed(self.layers):
            for name in (section, f"+{section}"):
                body = data.get(name)
                if body is not None and (key is None or (isinstance(body, dict) and key in body)):
                    return path, yaml_line(path, (name,) if key is None else (name, key))
        return (self.layers[-1][0] if self.layers else None), None


Check = Callable[["Report", Any, Where, dict[str, Any]], None]
"""Un controllo sul catalogo fuso: rapporto, catalogo validato, posizioni, contesto (`languages`, `classes`, `skills`)."""


def _flags(report: "Report", table: Any, where: Where, ctx: dict[str, Any]) -> None:
    """Alias doppi e descrizioni mancanti dei flag."""
    from pachimud.content.flags import KINDS, normalize


    for kind in KINDS:
        entries = getattr(table, kind)
        names = {normalize(n): n for n in entries}
        owner: dict[str, str] = {}
        for name, entry in entries.items():
            for alias in map(normalize, entry.aliases):
                other = names.get(alias) or owner.get(alias)
                if other is not None and other != name:
                    report.add(ERROR, "flag-alias-duplicate", f"{kind}: l'alias '{alias}' di {name} e' gia' di {other}", *where(kind, name))
                owner.setdefault(alias, name)
            for implied in entry.implies:
                if kind != "room" or normalize(implied) not in names:
                    report.add(ERROR, "flag-implies-unknown", f"{kind}: {name} implica '{implied}', che non e' un flag di stanza", *where(kind, name))
            for lang in ctx["languages"]:
                if not entry.description.get(lang):
                    report.add(WARNING, "flag-description-missing", f"{kind}: il flag {name} non ha la descrizione in '{lang}'", *where(kind, name))


def _objectives(report: "Report", table: Any, where: Where, ctx: dict[str, Any]) -> None:
    """Nome e descrizione di ogni obiettivo nei cataloghi di ogni lingua."""

    for oid in table.objectives:
        for lang in ctx["languages"]:
            for part in ("name", "desc"):
                if f"objectives.items.{oid}.{part}" not in ctx["catalogs"][lang]:
                    report.add(WARNING, "catalog-missing", f"[{lang}] manca la chiave objectives.items.{oid}.{part} (l'obiettivo {oid})", *where("objectives", oid))


def _specs(report: "Report", table: Any, where: Where, ctx: dict[str, Any]) -> None:
    """Soffi registrati, requisiti `flag:X`/`type:X` che esistono, descrizioni in ogni lingua."""
    from pachimud.content.flags import lookup
    from pachimud.fight.breath import known_breaths
    from pachimud.content.triggercheck import check_actions

    for name, entry in table.mob.items():
        file, line = where("mob", name)
        for trigger in entry.triggers:
            check_actions(report, f"spec mob {name}", "mob", trigger.actions, file or Path(), lambda *_k, line=line: line, (),
                          ctx["races"], ctx["classes"], {})

    flag_kind = {"mob": "mob", "object": "object_extra", "room": "room"}
    for kind in ("mob", "object", "room"):
        for name, entry in getattr(table, kind).items():
            if entry.breath is not None and (kind != "mob" or entry.breath not in known_breaths()):
                report.add(ERROR, "breath-unknown", f"spec {kind} {name}: il soffio '{entry.breath}' non e' registrato (o la spec non e' di un mob)", *where(kind, name))
            for req in entry.requires:
                if (req.startswith("flag:") and lookup(flag_kind[kind], req[5:]) is None) or (req.startswith("type:") and req[5:] not in ObjectType.__members__):
                    report.add(ERROR, "spec-requires-unknown", f"spec {kind} {name}: il requisito '{req}' nomina un flag o un tipo che non c'e'", *where(kind, name))
            for lang in ctx["languages"]:
                if not entry.description.get(lang):
                    report.add(WARNING, "spec-description-missing", f"spec {kind} {name}: manca la descrizione in '{lang}'", *where(kind, name))


def _equipment(report: "Report", table: Any, where: Where, ctx: dict[str, Any]) -> None:
    """Flag che esistono, slot per ogni flag che li usa, niente doppioni nelle liste, classi e abilita' note."""
    from pachimud.character.equipment import _PLACERS
    from pachimud.content.flags import lookup


    wear = [("keywords", k, f) for k, f in table.keywords.items()] + [("chain", None, f) for f in table.chain] + [("slots", f, f) for f in table.slots]
    for section, key, flag in wear:
        if lookup("object_wear", flag) is None:
            report.add(ERROR, "equipment-flag-unknown", f"equipment.{section}: '{flag}' non e' un flag di indossabilita' (object_wear)", *where(section, key))
        elif flag not in table.slots and flag not in _PLACERS:
            report.add(ERROR, "equipment-slot-missing", f"equipment.{section}: il flag {flag} non ha posizioni in `slots`", *where(section, key))
    for flag in table.anti_barbarian:
        if lookup("object_extra", flag) is None:
            report.add(ERROR, "equipment-flag-unknown", f"equipment.anti_barbarian: '{flag}' non e' un extra flag", *where("anti_barbarian"))
    for section in ("chain", "show_order", "anti_barbarian"):
        if doubles := sorted({x for x in getattr(table, section) if getattr(table, section).count(x) > 1}):
            report.add(ERROR, "table-duplicate", f"equipment.{section}: ripetuti {', '.join(doubles)}", *where(section))
    for name, cid in table.anti_classes.items():
        if cid not in ctx["classes"]:
            report.add(WARNING, "class-unknown", f"equipment.anti_classes: ANTI_{name} nomina la classe '{cid}', che non esiste", *where("anti_classes", name))
    for key, sid in table.skill_apply.items():
        if sid not in ctx["skills"]:
            report.add(WARNING, "skill-unknown", f"equipment.skill_apply: APPLY_{key} nomina la skill '{sid}', che non esiste", *where("skill_apply", key))


def _attacks(report: "Report", table: Any, where: Where, ctx: dict[str, Any]) -> None:
    """Soglie crescenti, punti favoriti che esistono, niente doppioni; i testi di ogni tipo d'attacco, punto e livello in ogni lingua."""

    limits = table.damage_levels
    if any(b <= a for a, b in zip(limits, limits[1:])):
        report.add(ERROR, "table-invalid", f"attacks.damage_levels: le soglie devono crescere ({limits})", *where("damage_levels"))
    if missing := [loc for loc in table.favoured if loc not in table.locations]:
        report.add(ERROR, "table-invalid", f"attacks.favoured: {', '.join(missing)} non sono in locations", *where("favoured"))
    if doubles := sorted({x for x in table.locations if table.locations.count(x) > 1}):
        report.add(ERROR, "table-duplicate", f"attacks.locations: ripetuti {', '.join(doubles)}", *where("locations"))
    keys = [*(("attacks", n, f"fight.attack.{a}.{p}") for n, a in [(None, "hit"), *table.attacks.items()] for p in ("verb3", "verb2", "noun")),
            *(("locations", None, f"fight.hitloc.{loc}") for loc in table.locations),
            *(("damage_levels", None, f"fight.dam.{lvl}.{who}") for lvl in range(len(limits) + 1) for who in ("you", "victim", "room"))]
    for lang in ctx["languages"]:
        for section, key, text in keys:
            if text not in ctx["catalogs"][lang]:
                report.add(WARNING, "catalog-missing", f"[{lang}] manca la chiave {text} (il testo di un colpo)", *where(section, key))


def _balance(report: "Report", table: Any, where: Where, ctx: dict[str, Any]) -> None:
    """Nomi che esistono (terreni, tipi di oggetto, pezzi d'armatura, taglie, posizioni, magie, lingue, razza di ripiego), valori ordinati, scaglioni crescenti."""
    _balance_names(report, table, where)
    for section, values in ((("character", "categories"), [c.below for c in table.character.categories]), (("alignment", "steps"), [-v for v in table.alignment.steps]),
                            (("admin", "countdown_marks"), [-v for v in table.admin.countdown_marks]), (("memorize_times",), [s.below for s in table.memorize_times])):
        if any(b <= a for a, b in zip(values, values[1:])):
            report.add(ERROR, "table-invalid", f"balance.{'.'.join(section)}: i valori devono essere ordinati (crescenti le categorie, i livelli, decrescenti il resto)",
                       *where(section[0]))
    limits = [f.up_to for f in table.bank_fees]
    if None in limits[:-1] or limits[-1] is not None or any(b <= a for a, b in zip(limits[:-2], limits[1:-1])):
        report.add(ERROR, "table-invalid", "balance.bank_fees: gli scaglioni devono crescere e l'ultimo non ha limite (`up_to: null`)", *where("bank_fees"))
    for step in table.blessing_steps:
        if step.spell not in ctx["skills"]:
            report.add(WARNING, "skill-unknown", f"balance.blessing_steps: la magia '{step.spell}' non esiste", *where("blessing_steps"))
    if ctx["races"] and table.character.fallback_race not in ctx["races"]:
        report.add(WARNING, "table-invalid", f"balance.character.fallback_race: la razza '{table.character.fallback_race}' non esiste (vale la prima in ordine alfabetico)",
                   *where("character"))
    for language in table.character.languages:
        if f"lang_{language}" not in ctx["skills"]:
            report.add(WARNING, "skill-unknown", f"balance.character.languages: manca l'abilita' lang_{language}", *where("character"))


def _balance_names(report: "Report", table: Any, where: Where) -> None:
    """I nomi di `SectorType`, `ObjectType`, `ObjectWearPosition`, `SizeType` e `Position` che le sezioni di `balance` nominano (e che ci siano tutti i
    terreni e tutte le taglie)."""
    from pachimud.character.enums import Position
    from pachimud.character.race.enums import ResistanceFlags, SizeType
    from pachimud.object.enums import ObjectWearPosition
    from pachimud.zone.room.enums import SectorType

    named = ((("movement_cost",), table.movement_cost, SectorType), (("item_saves",), table.item_saves, ObjectType),
             (("golem_armor",), table.golem_armor, ObjectWearPosition), (("character", "body_by_size"), table.character.body_by_size, SizeType),
             (("character", "regen_percent"), table.character.regen_percent, Position))
    for section, names, valid in named:
        for name in names:
            if name not in valid.__members__:
                report.add(ERROR, "table-invalid", f"balance.{'.'.join(section)}: '{name}' non e' un nome valido", *where(section[0], name))
    values = ((("combat", "elements"), table.combat.elements.values(), ResistanceFlags),
              (("combat", "breath_object_damage"), (t for d in table.combat.breath_object_damage.values() for t in d.stop), ObjectType),
              (("character", "no_ego_types"), table.character.no_ego_types, ObjectType))
    for section, names, valid in values:
        for name in names:
            if name not in valid.__members__:
                report.add(ERROR, "table-invalid", f"balance.{'.'.join(section)}: '{name}' non e' un nome valido", *where(section[0]))
    for section, names, valid in (named[0], named[3]):
        if missing := [s for s in valid.__members__ if s not in names]:
            report.add(ERROR, "table-invalid", f"balance.{'.'.join(section)}: manca {', '.join(missing)}", *where(section[0]))


def _calendar(report: "Report", table: Any, where: Where, ctx: dict[str, Any]) -> None:
    """I testi del calendario in ogni lingua: nome di ogni mese, giorno della settimana e frase dei mesi che ne hanno una."""
    wanted = ([f"weather.months.{m}" for m in range(table.months_per_year)] + [f"weather.weekdays.{d}" for d in range(table.days_per_week)]
              + [f"weather.month.{m}" for m in table.month_messages])
    for lang in ctx["languages"]:
        for key in wanted:
            if key not in ctx["catalogs"][lang]:
                report.add(WARNING, "catalog-missing", f"[{lang}] manca la chiave {key} (il calendario)", *where("months_per_year"))


def _ladders(table: Any) -> list[tuple[str, str, Any, bool, tuple[str, ...]]]:
    """Le scale di `presentation`: (nome, sezione, scala, crescente, modelli delle chiavi di traduzione del nome del gradino)."""
    c, e = table.consider, "commands.explore."
    return [("consider.level", "consider", c.level, True, (e + "consider.level.{}",)),
            ("consider.ratio", "consider", c.ratio, False, (e + "consider.ratio_m.{}", e + "consider.ratio_f.{}")),
            ("consider.damage", "consider", c.damage, True, (e + "consider.damage_level.{}",)),
            ("consider.attacks", "consider", c.attacks, True, (e + "consider.attack_count.{}",)),
            ("how_good", "how_good", table.how_good, True, ("commands.skills.how_good.{}",)),
            ("health.look", "health", table.health.look, False, (e + "look.status.{}",)),
            ("health.prompt", "health", table.health.prompt, False, ()),
            ("build.height", "build", table.build.height, False, (e + "look.heights.{}",)),
            ("build.weight", "build", table.build.weight, False, (e + "look.weights.{}",)),
            ("reception.rare", "reception", table.reception.rare, True, ("commands.reception.speech.{}",))]


def _presentation(report: "Report", table: Any, where: Where, ctx: dict[str, Any]) -> None:
    """Le scale di `presentation`: soglie nell'ordine giusto, testo di ogni gradino in ogni lingua; categorie dei comandi da 1 a 13; prompt numerati."""
    for name, section, ladder, rising, patterns in _ladders(table):
        limits = [step.limit for step in ladder.steps]
        if limits != sorted(set(limits), reverse=not rising):
            report.add(ERROR, "table-invalid", f"presentation.{name}: le soglie devono essere {'crescenti' if rising else 'decrescenti'}", *where(section))
        for lang in ctx["languages"]:
            for pattern in patterns:
                for step_name in [*(step.name for step in ladder.steps), ladder.beyond]:
                    if (key := pattern.format(step_name)) not in ctx["catalogs"][lang]:
                        report.add(WARNING, "catalog-missing", f"[{lang}] manca la chiave {key} (presentation.{name})", *where(section))
    categories = table.command_categories
    for kind, values in (("groups", categories.groups), ("commands", categories.commands)):
        for key, number in values.items():
            if not 1 <= number <= 13:
                report.add(ERROR, "table-invalid", f"presentation.command_categories.{kind}.{key}: la categoria va da 1 a 13", *where("command_categories", kind))
    if bad := [n for n in table.prompt.presets if n < 1]:
        report.add(ERROR, "table-invalid", f"presentation.prompt.presets: numeri da 1 in su ({bad})", *where("prompt", "presets"))


def _gmcp(report: "Report", table: Any, where: Where, ctx: dict[str, Any]) -> None:
    """Il profilo del client italiano: soglie nell'ordine giusto, nomi di posizioni, resistenze e tipi che esistono, i quattro `look_types`."""
    from pachimud.character.race.enums import ResistanceFlags
    from pachimud.object.enums import ObjectWearPosition

    for name, ladder, rising in (("alignment", table.alignment, True), ("armor", table.armor, False), ("bonus", table.bonus, False),
                                 ("condition", table.condition, False), ("hour", table.hour, False)):
        limits = [step.limit for step in ladder.steps]
        if limits != sorted(set(limits), reverse=not rising):
            report.add(ERROR, "table-invalid", f"gmcp.{name}: le soglie devono essere {'crescenti' if rising else 'decrescenti'}", *where(name))
    limits = [step.limit for step in table.wear_loss.steps]
    if limits != sorted(set(limits)):
        report.add(ERROR, "table-invalid", "gmcp.wear_loss: le soglie devono essere crescenti", *where("wear_loss"))
    for section, names, valid in (("slots", table.slots, ObjectWearPosition), ("resistances", table.resistances, ResistanceFlags), ("object_types", table.object_types, ObjectType)):
        for name in names:
            if name not in valid.__members__:
                report.add(ERROR, "table-invalid", f"gmcp.{section}: '{name}' non e' un nome valido", *where(section, name))
    if missing := {"room", "mob", "object", "player"} - set(table.look_types):
        report.add(ERROR, "table-invalid", f"gmcp.look_types: manca {', '.join(sorted(missing))}", *where("look_types"))


CHECKS: dict[str, Check] = {"flags": _flags, "objectives": _objectives, "specs": _specs, "equipment": _equipment, "attacks": _attacks,
                            "balance": _balance, "calendar": _calendar, "presentation": _presentation, "gmcp": _gmcp}
"""I controlli sul catalogo fuso, per nome del catalogo."""


def check_tables(report: "Report", roots: list[Path], ctx: dict[str, Any]) -> None:
    """Controlla i file `tables/<catalogo>.yaml` di ogni strato e poi ogni catalogo fuso. `ctx`: `languages` (le lingue dei cataloghi di
    traduzione), `catalogs` (lingua -> chiavi), `classes` e `skills` definite."""

    for name, model in tables.MODELS.items():
        layers: list[tuple[Path, dict[str, Any]]] = []
        base = tables.read(name, [])  # i valori di serie di un catalogo di estensione (vuoto per quelli del nucleo): uno strato puo' scriverne solo alcuni
        for path in tables.files(name, roots):
            try:
                data = tables.parse(path)
            except (OSError, yaml.YAMLError) as exc:
                _exception_issue(report, path, exc)
                continue
            if not isinstance(data, dict):
                report.add(ERROR, "table-invalid", f"{name}: atteso un elenco di sezioni (chiave: valore)", path)
                continue
            report.unknown_keys(path, [model], data)
            try:
                model.model_validate(deep_merge(base, data))
            except ValidationError as exc:
                _schema_issues(report, path, exc)
                continue
            layers.append((path, data))
        try:
            merged = model.model_validate(reduce(deep_merge, (d for _, d in layers), base))
        except ValidationError as exc:
            report.add(ERROR, "table-invalid", f"{name}: gli strati insieme non vanno: {str(exc).splitlines()[0]}", layers[-1][0] if layers else None)
            continue
        if (check := CHECKS.get(name)) is not None:
            check(report, merged, Where(layers), ctx)
