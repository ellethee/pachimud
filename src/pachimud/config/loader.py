import os
from pathlib import Path
from typing import Any, TypeVar

import yaml
from logging import getLogger
from pydantic import TypeAdapter
from typing_extensions import TypeForm

from .schema.pachimud import PachimudConfig
from .yaml_loader import YamlLoader

log = getLogger(__name__)
YamlType = TypeVar("YamlType")

def rebase_paths(raw: dict[str, Any], base: Path) -> dict[str, Any]:
    """Copia di `raw` (il YAML di `pachimud.yaml`) con `definition_path` ed `extra_definition_paths` relativi risolti rispetto a `base`,
    la cartella del file di configurazione: cosi' `--cfg-path` funziona da qualunque cartella e un pacchetto scrive `definitions`
    senza conoscere percorsi assoluti."""

    def absolute(value: Any) -> Any:
        if not isinstance(value, str):
            return value
        path = Path(value).expanduser()
        return str(path if path.is_absolute() else Path(os.path.normpath(base / path)))

    out = dict(raw)
    out["definition_path"] = absolute(out.get("definition_path", "./definitions"))  # anche il predefinito segue il file
    if isinstance(out.get("extra_definition_paths"), list):
        out["extra_definition_paths"] = [absolute(v) for v in out["extra_definition_paths"]]
    return out


def load_yaml(file_path: str | Path, cfg_class: TypeForm[YamlType]) -> YamlType:
    """Carica e valida un file YAML tramite un modello Pydantic."""
    with open(file_path, "r", encoding="utf-8") as file:
        data = yaml.load(file, Loader=YamlLoader)  # noqa: S506 - il lettore e' quello sicuro

    return TypeAdapter(cfg_class).validate_python(data)


def load_pachimud_config(file_path: str | Path) -> PachimudConfig:
    """Carica la configurazione Pachimud; le chiavi sconosciute (`securiy:`) danno un avviso, non un errore."""
    from pachimud.content.keycheck import unknown_keys  # import locale: `content` importa questo modulo

    with open(file_path, "r", encoding="utf-8") as file:
        raw = yaml.load(file, Loader=YamlLoader)  # noqa: S506 - il lettore e' quello sicuro
    base = Path(file_path).resolve().parent
    config = TypeAdapter(PachimudConfig).validate_python(rebase_paths(raw or {}, base))
    for loc, key, close in unknown_keys([PachimudConfig], raw):
        hint = f": forse volevi '{close}'?" if close else ""
        log.warning("%s: chiave sconosciuta '%s' (ignorata)%s", file_path, ".".join(map(str, loc)), hint)
    return config
