"""Contenuti di base: il minimo per giocare (razze human/elf/dwarf/halfling, classi warrior/cleric/mage/thief e le abilita' e magie essenziali).
Si attiva con `extensions: [pachimud.packs.base]`; `pachimud.packs.classic` lo comprende e vi aggiunge il resto."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cartella dei contenuti del pacchetto, applicata dopo quella del nucleo."""
