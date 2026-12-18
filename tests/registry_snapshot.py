"""Fotografia dei registri dei punti di estensione, per provare che passarli su un registro comune (F11.12 punto 5) non cambia nulla.

Si lancia come script (`python -I tests/registry_snapshot.py core|all`): un processo a parte per ogni fotografia, perche' importare le
estensioni e' irreversibile. Scrive su stdout un JSON con:

- `state`: dopo il caricamento (comandi, handler di serie, estensioni, social) per ogni registro le voci in ordine `[chiave, modulo d'origine,
  voce]`, gli ascoltatori di ogni evento, i gruppi di comandi, i cataloghi di `tables/` e le tabelle su `Base.metadata`;
- `steps`: cosa cambia rispetto a `state` registrando un'estensione finta (`regfake`) in ogni registro e poi togliendola con
  `unregister_module`, con `restore` di una fotografia e con `isolated` (che rimette anche una voce di serie sostituita nel blocco).

`core`: nessuna estensione; `all`: le estensioni di `pachimud.yaml.example`."""

import importlib
import json
import logging
import sys
import types
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))  # `-I` toglie la cartella dello script da `sys.path`

from command_snapshot import extensions_of_example  # noqa: E402

FAKE = '''
from pydantic import BaseModel
from sqlalchemy.orm import Mapped, mapped_column

from pachimud import hooks
from pachimud.api import (CharacterExt, aggression_spare, area_info, character_deleter, character_state, command, death_rule, death_save, mob_field,
    mob_special, model_module, object_field, object_handler, object_special, on_event, prompt_token, pvp_allowed, quit_blocker, spell_blocker, room_special,
    room_view, spell_handler, take_refusal, trigger_action, trigger_condition, vitals_field, zone_file, zone_loader)
from pachimud.command.registry import command_interceptor
from pachimud.database.base import Base

GROUP = "regfake"


class Field(BaseModel):
    x: int = 0


class RegfakeState(CharacterExt, Base):
    __tablename__ = "ext_regfake"
    __table_args__ = {"extend_existing": True}  # `restore` non toglie la tabella da `Base.metadata`: la si ridefinisce
    n: Mapped[int] = mapped_column(default=0)


def check(report, files, mobs, objects, rooms): ...


@spell_handler("regfake_spell")
def h1(skill, caster, target, level): ...
@object_handler("regfake_obj")
def h2(skill, caster, target, level): ...
@mob_special("regfake_mob")
def s1(owner, event, **ctx): return False
@object_special("regfake_object")
def s2(owner, event, **ctx): return False
@room_special("regfake_room")
def s3(owner, event, **ctx): return False
@command("regfakecmd", aliases=("rgfk",))
def c1(character): ...
@command_interceptor
def i1(character, cmd, args): return False
@pvp_allowed
def p1(a, b): return False
@death_rule
def p2(a, b): return False
@death_save
def p2b(a, b): return False
@quit_blocker
def p3(ch): return None
@spell_blocker
def p3b(skill, caster, target): return None
@prompt_token("Q")
def p4(ch): return ""
@vitals_field
def p5(ch): return {}
@hooks.gmcp_package("Regfake.Info")
def p6(player): return {}
@aggression_spare
def p7(mob, target): return False
@zone_loader
def p8(zone, manager): ...
@room_view
def p9(room, who): return []
@take_refusal
def p10(ch, obj, container): return None
@area_info
def p11(ch): return None
@character_deleter
async def p12(session, name): ...
@trigger_condition("regfake_cond")
def t1(value, ctx, who): return True
@trigger_action("regfake_act")
def t2(args, ctx): return True
def ev(server): ...
on_event("hour", ev)

mob_field("regfake", Field)
object_field("regfake", Field)
zone_file("regfake", Field, check)
character_state("regfake", RegfakeState)
model_module("regfake.models")
'''
"""Un'estensione finta che registra una voce in ogni registro (il modulo `regfake`, i modelli in `regfake.models`)."""


def _fake() -> None:
    """Importa da capo l'estensione finta (come la ricarica: classi e funzioni nuove)."""
    for name in ("regfake", "regfake.models"):
        sys.modules[name] = module = types.ModuleType(name)
    exec(compile(FAKE, "regfake.py", "exec"), sys.modules["regfake"].__dict__)  # noqa: S102 - codice fisso di questo file


def _origin(value: Any) -> str:
    """Il modulo d'origine di una voce: quello della funzione o della classe, il nome di un modulo registrato."""
    return getattr(value, "__module__", "") or getattr(value, "__name__", "") or ""


def _describe(value: Any) -> str:
    """La voce in testo: `modulo.nome` della funzione o della classe, il nome del modulo, il prefisso di un file di zona."""
    if isinstance(value, types.ModuleType):
        return value.__name__
    if (prefix := getattr(value, "prefix", None)) is not None:
        return f"ZoneFile({prefix}, {value.schema_name}, {_describe(value.model)}, {_describe(value.check)}, {value.provides_rooms})"
    name = getattr(value, "__qualname__", None) or getattr(value, "__name__", None) or type(value).__name__
    return f"{getattr(value, '__module__', '')}.{name}"


def tables() -> dict[str, dict[Any, Any]]:
    """I registri per nome (i dizionari globali di ogni punto di estensione)."""
    from pachimud import hooks
    from pachimud.command import registry as commands
    from pachimud.fight import breath
    from pachimud.mob.schema import extra_fields as mob_fields
    from pachimud.object.schema import extra_fields as object_fields
    from pachimud.shop import handlers as shop
    from pachimud.skill import handlers
    from pachimud.spec import registry as specs
    from pachimud.trigger import registry as triggers

    return {
        "spell_handler": handlers._HANDLERS, "object_handler": handlers._OBJECT_HANDLERS, "mob_special": specs._REGISTRY["mob"],
        "object_special": specs._REGISTRY["object"], "room_special": specs._REGISTRY["room"], "command": commands.COMMANDS,
        "command_interceptor": commands.INTERCEPTORS, "mob_field": mob_fields.MOB_FIELDS, "object_field": object_fields.OBJECT_FIELDS,
        "pvp_allowed": hooks.PVP_ALLOWED, "death_rule": hooks.DEATH_RULES, "death_save": hooks.DEATH_SAVERS, "quit_blocker": hooks.QUIT_BLOCKERS, "spell_blocker": hooks.SPELL_BLOCKERS, "prompt_token": hooks.PROMPT_TOKENS,
        "vitals_field": hooks.VITALS_FIELDS, "zone_file": hooks.ZONE_FILES, "gmcp_package": hooks.GMCP_PACKAGES,
        "aggression_spare": hooks.AGGRESSION_SPARES, "zone_loader": hooks.ZONE_LOADERS, "room_view": hooks.ROOM_VIEWS,
        "take_refusal": hooks.TAKE_REFUSALS, "area_info": hooks.AREA_INFOS, "character_state": hooks.CHARACTER_STATES,
        "model_module": hooks.MODEL_MODULES, "character_deleter": hooks.CHARACTER_DELETERS, "trigger_condition": triggers.CONDITIONS,
        "trigger_action": triggers.ACTIONS, "shop_handler": shop._HANDLERS, "breath_weapon": breath._BREATHS, "breath_resistance": breath._RESISTANCES, "breath_warning": breath._WARNINGS,
    }


def state() -> dict[str, Any]:
    """Il contenuto di ogni registro, in ordine."""
    from pachimud.command.registry import GROUPS
    from pachimud.config import tables as catalogs
    from pachimud.database.base import Base
    from pachimud.weather import events

    out: dict[str, Any] = {name: [[str(k), _origin(v), _describe(v)] for k, v in table.items()] for name, table in tables().items()}
    out["events"] = {e: [_describe(f) for f in ls] for e, ls in events._listeners.items()}
    out["groups"] = [[g, d, [c.name for c in cs]] for g, (d, cs) in GROUPS.items()]
    out["tables"] = [[name, _describe(model)] for name, model in catalogs.MODELS.items()]
    out["metadata"] = sorted(Base.metadata.tables)
    return out


def diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Cosa cambia da `before` ad `after`, registro per registro: voci aggiunte, tolte e, se l'ordine e' cambiato, il nuovo ordine delle altre."""
    out: dict[str, Any] = {}
    for name in before:
        old, new = before[name], after[name]
        if isinstance(old, dict):  # gli eventi: una lista per evento
            old = [[e, f] for e, fs in old.items() for f in fs]
            new = [[e, f] for e, fs in new.items() for f in fs]
        added, removed = [x for x in new if x not in old], [x for x in old if x not in new]
        kept = [x for x in new if x in old]
        reordered = kept if kept != [x for x in old if x in new] else []
        if added or removed or reordered:
            out[name] = {"added": added, "removed": removed, "reordered": reordered}
    return out


def steps() -> dict[str, Any]:
    """`unregister_module`, `restore` e `isolated` su un'estensione finta: cosa resta rispetto alla fotografia iniziale."""
    from pachimud import registries
    from pachimud.skill import handlers

    start = state()
    out: dict[str, Any] = {}
    _fake()
    out["registered"] = diff(start, state())
    out["unregister_count"] = registries.unregister_module("regfake")
    out["after_unregister_module"] = diff(start, state())
    snap = registries.snapshot()
    _fake()
    registries.restore(snap)
    out["after_restore"] = diff(start, state())
    name = next(iter(handlers._HANDLERS))
    with registries.isolated():
        _fake()
        handlers._HANDLERS[name] = sys.modules["regfake"].h1  # una voce di serie sostituita nel blocco torna com'era
        builtin = types.FunctionType(sys.modules["regfake"].h2.__code__, {}, "regfake_builtin")
        builtin.__module__ = "pachimud.regfake_builtin"  # una voce di `pachimud.*` registrata nel blocco resta
        handlers.spell_handler("regfake_builtin")(builtin)
    out["after_isolated"] = diff(start, state())
    return out


def snapshot(extensions: list[str]) -> dict[str, Any]:
    """La fotografia dei registri come li riempie il server (comandi, handler, estensioni, social) e dei passi su un'estensione finta."""
    logging.disable(logging.CRITICAL)
    from pachimud.command import discover_commands
    from pachimud.command.definitions import PACKAGED
    from pachimud.command.layers import apply_command_definitions
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.extensions import load_extensions
    from pachimud.skill.handlers import load_builtin_handlers
    from pachimud.social.actions import register_socials
    from pachimud.social.loader import load_socials

    discover_commands()
    load_builtin_handlers()
    load_extensions(extensions)
    paths = [getattr(importlib.import_module(e), "definitions_path", None) for e in extensions]
    apply_command_definitions([PACKAGED, *(Path(x) for x in paths if x is not None)])  # comandi e alias YAML delle estensioni, come il server
    register_socials(load_socials([PACKAGED_DEFINITIONS, *(Path(x) for x in paths if x is not None)]))
    return {"state": state(), "steps": steps()}


if __name__ == "__main__":
    which = sys.argv[1]
    json.dump(snapshot(extensions_of_example() if which == "all" else []), sys.stdout, ensure_ascii=False, sort_keys=True, indent=0)
