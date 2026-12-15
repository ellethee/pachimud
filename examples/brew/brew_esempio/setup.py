"""Gli agganci al nucleo (solo `pachimud.api`): lettura dei `brew*.yaml` e controllo di `validate`."""

from pathlib import Path
from typing import Any

from pachimud.api import zone_file, zone_loader
from pachimud.config.loader import load_yaml

from brew_esempio.schema import BrewFile


def read_zone(zone: Any, manager: Any) -> None:
    """Mette nel catalogo le ricette dei `brew*.yaml` della zona."""
    catalog = manager.rooms.ext.setdefault("brew", {})
    for file in (f for path in zone.paths for f in sorted(path.rglob("brew*.yaml"))):
        for recipe in load_yaml(file, BrewFile).recipes:
            catalog[recipe.id] = recipe


def check_recipes(report: Any, files: list[tuple[Any, Path, Any]], mobs: Any, objects: Any, rooms: Any) -> None:
    """`validate`: id duplicati e oggetti inesistenti (ingredienti e risultato)."""
    from pachimud.content.validate import ERROR, yaml_line  # in funzione: rompe un ciclo di import

    seen: dict[str, Path] = {}
    for data, file, _zone in files:
        for i, recipe in enumerate(data.recipes):
            if recipe.id in seen:
                report.add(ERROR, "recipe-duplicate", f"ricetta '{recipe.id}': id gia' usato in {seen[recipe.id]}", file, yaml_line(file, ("recipes", i, "id")))
            seen[recipe.id] = file
            for vnum in (*recipe.ingredients, recipe.result):
                if vnum not in objects:
                    report.add(ERROR, "recipe-object-missing", f"ricetta '{recipe.id}': l'oggetto {vnum} non esiste", file, yaml_line(file, ("recipes", i)))


def setup() -> None:
    """Idempotente: la ricarica a caldo delle estensioni puo' richiamarla."""
    zone_file("brew", BrewFile, check_recipes)
    zone_loader(read_zone)
