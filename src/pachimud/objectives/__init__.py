"""Obiettivi di profilo (manuale del giocatore 12): catalogo e avanzamento."""

from pachimud.objectives.catalog import BY_ID, OBJECTIVES, Objective
from pachimud.objectives.service import add, flush, once

__all__ = ["BY_ID", "OBJECTIVES", "Objective", "add", "flush", "once"]
