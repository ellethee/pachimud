"""Dove stanno i contenuti che viaggiano col pacchetto."""

from pathlib import Path

PACKAGED_DEFINITIONS = Path(__file__).resolve().parent.parent / "definitions"
"""Classi, razze, tabelle e testi di default: il primo strato dei contenuti, sempre presente."""
