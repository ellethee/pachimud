import os
from pathlib import Path
from typing import Any, TypeVar

import yaml
from logging import getLogger
from pydantic import TypeAdapter, ValidationError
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


class ConfigError(Exception):
    """Un problema della configurazione (`pachimud.yaml`) spiegato in modo che lo legga chi gestisce il server: il CLI lo stampa in una riga."""


def read_raw_config(file_path: str | Path) -> dict[str, Any]:
    """Il YAML di `pachimud.yaml` com'e' (senza validarlo); `ConfigError` se manca, non si legge o non e' un dizionario YAML."""
    path = Path(file_path)
    try:
        with open(path, "r", encoding="utf-8") as file:
            raw = yaml.load(file, Loader=YamlLoader)  # noqa: S506 - il lettore e' quello sicuro
    except FileNotFoundError:
        raise ConfigError(f"configurazione non trovata: {path} (`pachimud new world` ne crea una con un mondo di tre stanze, oppure indica `--cfg-path`)") from None
    except OSError as exc:
        raise ConfigError(f"configurazione illeggibile: {path}: {exc.strerror or exc}") from None
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f":{mark.line + 1}:{mark.column + 1}" if mark is not None else ""
        problem = getattr(exc, "problem", None) or str(exc).splitlines()[0]
        raise ConfigError(f"{path}{where}: YAML non valido: {problem}") from None
    if raw is not None and not isinstance(raw, dict):
        raise ConfigError(f"{path}: la configurazione deve essere un dizionario di chiavi, non {type(raw).__name__}")
    return raw or {}


def load_pachimud_config(file_path: str | Path) -> PachimudConfig:
    """Carica la configurazione Pachimud; le chiavi sconosciute (`securiy:`) danno un avviso, non un errore.
    I problemi (file mancante, YAML rotto, valori sbagliati) sono `ConfigError`."""
    from pachimud.content.keycheck import unknown_keys  # import locale: `content` importa questo modulo

    raw = read_raw_config(file_path)
    base = Path(file_path).resolve().parent
    try:
        config = TypeAdapter(PachimudConfig).validate_python(rebase_paths(raw, base))
    except ValidationError as exc:
        details = "; ".join(f"{'.'.join(map(str, e['loc'])) or '(radice)'}: {e['msg']}" for e in exc.errors())
        raise ConfigError(f"{file_path}: valori non validi: {details}") from None
    for loc, key, close in unknown_keys([PachimudConfig], raw):
        hint = f": forse volevi '{close}'?" if close else ""
        log.warning("%s: chiave sconosciuta '%s' (ignorata)%s", file_path, ".".join(map(str, loc)), hint)
    return config
