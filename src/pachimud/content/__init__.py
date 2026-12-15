"""Strumenti per i contenuti (classi, razze, skill, zone, tabelle, cataloghi): validazione (`pachimud validate`) e creazione guidata
(`pachimud new`). La logica sta qui, cosi' la riusano i test e gli strumenti esterni (l'editor)."""

from .report import Index, Issue, Report
from .validate import roots_from_config, validate_content

__all__ = ["Index", "Issue", "Report", "roots_from_config", "validate_content"]
