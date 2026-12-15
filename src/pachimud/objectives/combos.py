"""Le combinazioni di classi "particolari" (`definitions/tables/objective_combos.yaml`, a strati) per l'obiettivo SPERIMENTATORE."""

from __future__ import annotations

from pydantic import BaseModel, Field

from pachimud.config import tables

PARTICULAR: set[frozenset[str]] = set()
"""Le combo particolari, ognuna come insieme di id di classe."""


class ComboFile(BaseModel):
    """`tables/objective_combos.yaml`."""

    combos: list[list[str]] = Field(default_factory=list)


def _install(table: ComboFile) -> None:
    """Copia le combo lette nell'insieme."""
    PARTICULAR.clear()
    PARTICULAR.update(frozenset(c) for c in table.combos)


tables.register("objective_combos", ComboFile, _install)
