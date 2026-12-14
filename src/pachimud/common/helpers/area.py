"""Nome di "area": etichetta libera che raggruppa stanze/mob/oggetti/reset di una zona, usata per
spezzare i file YAML (`rooms_<area>.yaml`) e rimetterli insieme all'export."""

import re
from pathlib import Path
from typing import Annotated

from pydantic import StringConstraints

_AREA_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]*$"

AreaName = Annotated[str, StringConstraints(pattern=_AREA_PATTERN)]
"""Tipo Pydantic per l'`area` di un file o di una singola voce YAML."""


def area_from_filename(path: Path, stem: str) -> str | None:
    """Area ricavata dal nome di `<stem>-<area>.yaml` / `<stem>_<area>.yaml`; `None` per `<stem>.yaml`
    (o se il suffisso non e' un nome di area valido)."""
    suffix = path.stem[len(stem) + 1 :]
    return suffix if suffix and re.match(_AREA_PATTERN, suffix) else None


def filename_for_area(stem: str, area: str | None) -> str:
    """Inverso di `area_from_filename`: `rooms.yaml` senza area, `rooms_<area>.yaml` con."""
    return f"{stem}.yaml" if area is None else f"{stem}_{area}.yaml"
