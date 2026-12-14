"""I programmi dei file `program*.yaml` delle zone (azioni con un nome, richiamate da `mpcall`), letti una volta sola per server."""

from __future__ import annotations

from logging import getLogger
from pathlib import Path
from typing import Any

from pachimud.config import load_yaml
from pachimud.trigger.schema import Program, ProgramsFile

log = getLogger(__name__)


def load_programs(paths: list[Path]) -> dict[str, Program]:
    """Legge i `program*.yaml` sotto le cartelle di zona `paths` (id -> programma; vale l'ultimo); un file errato e' loggato e saltato."""
    found: dict[str, Program] = {}
    for path in paths:
        for file in sorted(path.rglob("program*.yaml")):
            try:
                found.update({p.id: p for p in load_yaml(file, ProgramsFile).programs})
            except Exception:
                log.exception("Programmi: file %s non letto", file)
    return found


def get_programs(srv: Any) -> dict[str, Program]:
    """I programmi del server (`srv.trigger_programs`), letti dalle zone la prima volta; `invalidate` li fa rileggere."""
    found = getattr(srv, "trigger_programs", None)
    if found is None:
        manager = srv.zone_manager
        if not manager.zones:
            manager.load_zones()
        found = load_programs([p for zone in manager.zones.values() for p in zone.paths])
        srv.trigger_programs = found
    return found


def invalidate(srv: Any) -> None:
    """Fa rileggere i programmi al prossimo accesso (dopo la ricarica delle zone)."""
    srv.trigger_programs = None
