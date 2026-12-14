"""Trigger (scripting alla MUDProg) di mob, oggetti e stanze: vedi `docs/trigger.md`. Qui solo lo schema; il motore e' in `engine`."""

from .schema import OWNER_TYPES, TRIGGER_TYPES, VARIABLES, IfBlock, Trigger

__all__ = ["OWNER_TYPES", "TRIGGER_TYPES", "VARIABLES", "IfBlock", "Trigger"]
