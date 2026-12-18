"""Genera i JSON Schema (per l'autocompletamento degli YAML nell'editor) dai modelli Pydantic."""

import json
from pathlib import Path

from pydantic import BaseModel

from pachimud.character.classes.schema.loader_class import LoaderClass
from pachimud.character.race.schema.loader_race import LoaderRace
from pachimud.config.schema.pachimud import PachimudConfig
from pachimud.object.schema.loader_object import LoaderObjectsFile
from pachimud.quest.schema import LoaderQuestsFile
from pachimud.hooks import ZONE_FILES
from pachimud.transport.schema import LoaderTransportsFile
from pachimud.mob.schema.extra_fields import MOB_FIELDS
from pachimud.object.schema.extra_fields import OBJECT_FIELDS
from pachimud.mob.schema.loader_mob import LoaderMobsFile
from pachimud.zone.room.schema.loader_room import LoaderRoomsFile
from pachimud.zone.schema.loader_zone import LoaderResetFile, LoaderZone
from pachimud.content.flags import catalog_dict
from pachimud.skill.schema.loader_skill import LoaderSkill
from pachimud.spec.catalog import catalog_dict as spec_catalog
from pachimud.trigger.schema import ProgramsFile
from pachimud.command.definitions import CommandsFile
from pachimud.config import gmcp as _gmcp  # noqa: F401  # registra il catalogo gmcp
from pachimud.config.tables import MODELS as TABLES

SCHEMAS: dict[str, type[BaseModel]] = {
    "pachimud": PachimudConfig,
    "character-class": LoaderClass,
    "race": LoaderRace,
    "zone": LoaderZone,
    "rooms": LoaderRoomsFile,
    "mobs": LoaderMobsFile,
    "objects": LoaderObjectsFile,
    "quests": LoaderQuestsFile,
    "programs": ProgramsFile,
    "transports": LoaderTransportsFile,
    "resets": LoaderResetFile,
    "skill": LoaderSkill,
}
"""Nome del file `<nome>.json` -> modello Pydantic da cui e' generato."""

DEFAULT_OUT_DIR = Path(__file__).parent / "schema" / "json-schema"


def export_json_schemas(out_dir: Path = DEFAULT_OUT_DIR) -> list[Path]:
    """Scrive un `<nome>.json` per ogni modello di `SCHEMAS` in `out_dir` e ne ritorna i percorsi."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    schemas = {**SCHEMAS, "commands": CommandsFile, **{f"table-{n}": m for n, m in TABLES.items()},  # i cataloghi di `tables/`
               **{k.schema_name: k.model for k in ZONE_FILES.values()}}  # i file di zona delle estensioni attive
    for name, model in schemas.items():
        path = out_dir / f"{name}.json"
        schema = model.model_json_schema()
        if name == "mobs":  # i campi dei mob delle estensioni attive (`mob_field`)
            schema["$defs"]["LoaderMob"]["properties"].update({k: m.model_json_schema() for k, m in MOB_FIELDS.items()})
        if name == "objects":  # i campi degli oggetti delle estensioni attive (`object_field`)
            for definition in schema.get("$defs", {}).values():
                if "ext" in definition.get("properties", {}) and "short_description" in definition["properties"]:
                    definition["properties"].update({k: m.model_json_schema() for k, m in OBJECT_FIELDS.items()})
        path.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n")
        written.append(path)

    flags = out_dir / "flags.json"  # il catalogo dei flag validi (non e' uno schema: serve alle liste di scelta dell'editor)
    flags.write_text(json.dumps(catalog_dict(), indent=2, ensure_ascii=False) + "\n")
    written.append(flags)

    specs = out_dir / "specs.json"  # le spec_proc di mob, oggetti e stanze (nome, stato, requisiti): lista di scelta per `spec:`
    specs.write_text(json.dumps(spec_catalog(), indent=2, ensure_ascii=False) + "\n")
    written.append(specs)
    return written
