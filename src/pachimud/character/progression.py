"""Tabelle di progressione (hole, rinascita, tetto PE di gruppo, bonus al colpire), in `definitions/tables/progression.yaml`."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS


class Band(BaseModel):
    """Fascia di livelli: vale fino al livello `upto` compreso."""

    upto: int
    value: int


def band_value(bands: list[Band], level: int) -> int:
    """Il valore della prima fascia che contiene `level` (oltre l'ultima vale l'ultima, 0 se la tabella e' vuota)."""
    return next((b.value for b in bands if level <= b.upto), bands[-1].value if bands else 0)


class Respawn(BaseModel):
    """Rinascita dopo la morte."""

    one_hp_above: int = 20
    floor_percent: int = 50


class GroupExpCap(BaseModel):
    """Tetto di PE per uccisione."""

    base: int = 150000
    per_member: int = 100000
    max: int = 800000

    def cap(self, others: int) -> int:
        """Il tetto con `others` altri membri nel gruppo."""
        return min(self.max, self.base + self.per_member * max(0, others))


class ProgressionTables(BaseModel):
    """Tutte le tabelle di `progression.yaml`."""

    death_hole: list[Band] = []
    respawn: Respawn = Respawn()
    group_exp_cap: GroupExpCap = GroupExpCap()
    to_hit_bonus: dict[str, list[Band]] = {}


def load_progression(roots: list[Path]) -> ProgressionTables:
    """Legge `tables/progression.yaml` da ogni cartella: l'ultima che ha il file vince, chiave per chiave."""
    data: dict[str, Any] = {}
    for root in roots:
        path = root / "tables" / "progression.yaml"
        if path.is_file():
            data.update(load_yaml(path, dict))
    return ProgressionTables.model_validate(data)


@lru_cache(maxsize=1)
def _packaged() -> ProgressionTables:
    """Le tabelle di serie, per chi non ha un server (test, strumenti)."""
    return load_progression([PACKAGED_DEFINITIONS])


def progression_of(creature: Any) -> ProgressionTables:
    """Le tabelle del server di `creature`, o quelle di serie."""
    return getattr(getattr(creature, "srv", None), "progression", None) or _packaged()
