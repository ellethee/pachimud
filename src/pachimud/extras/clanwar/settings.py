"""Le impostazioni delle guerre di clan: `extension_settings: {clanwar: {...}}` in `pachimud.yaml` (tutte facoltative)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Settings(BaseModel):
    """Modalita' di morte, tempi, gloria e pausa."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["pk", "safe"] = "pk"
    """`pk`: morte normale (cadavere e perdite del nucleo), PKILL consentito solo tra i due clan in guerra; `safe`: l'ucciso torna alla stanza iniziale a PF pieni, senza perdite."""
    accept_hours: int = Field(default=24, ge=1)
    """Ore che ha il Cerchio di Guerra sfidato per accettare (la dichiarazione decade anche all'ora d'inizio)."""
    start_hours: int = Field(default=48, ge=1)
    """Ore dalla dichiarazione all'inizio: chi dichiara sceglie l'argomento `ore` entro `start_hours` +- `start_tolerance`."""
    start_tolerance: int = Field(default=4, ge=0)
    duration_hours: int = Field(default=24, ge=1)
    """Durata della guerra, in ore reali."""
    glory_win: int = Field(default=20, ge=0)
    glory_loss: int = Field(default=10, ge=0)
    """Gloria al vincitore e gloria tolta allo sconfitto (mai sotto zero); il pareggio non cambia nulla."""
    cooldown_hours: int = Field(default=72, ge=0)
    """Ore dalla fine di una guerra prima che gli stessi due clan possano farsene un'altra."""


def load(srv: Any) -> Settings:
    """Le impostazioni lette da `srv.cfg.extension_settings["clanwar"]` (assenti: i valori di serie)."""
    return Settings.model_validate(srv.cfg.extension_settings.get("clanwar", {}))
