"""Contenuti classici: il resto delle classi, delle razze, delle skill e delle magie, i social e le zone `summons`/`survival`. Si attiva con
`extensions: [pachimud.packs.classic]` e comprende `pachimud.packs.base` (le 4 razze e le 4 classi di base con le abilita' essenziali)."""

from pathlib import Path

from pachimud.packs import base

definitions_path = [base.definitions_path, Path(__file__).resolve().parent / "definitions"]
"""Le cartelle di contenuti del pacchetto, applicate dopo quella del nucleo: prima quella di `base`, poi la propria."""
