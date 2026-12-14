"""Pacchetto di esempio per PachiMud: classe, razza, incantesimi, spec_proc, comando, trigger in Python, un tipo d'attacco (`tables/attacks.yaml`), stato per personaggio (`ext_pacco_esempio`) e zona usando solo i punti di
estensione (`pachimud.api`).

Si attiva da `pachimud.yaml` con una riga sola (il percorso e' la cartella che contiene il pacchetto `pacco_esempio`):

    extensions: ["/percorso/examples/pacco_esempio:pacco_esempio"]

`definitions_path` (sotto) porta con se' i contenuti YAML: non serve `extra_definition_paths` ne' `PYTHONPATH`. Installato (`pip`/`uv`),
l'entry point `pachimud.extensions` di `pyproject.toml` fa lo stesso senza scrivere nulla in `extensions:`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent.parent / "definitions"
"""La cartella di contenuti del pacchetto: il caricatore delle estensioni la aggiunge da solo agli strati."""


def register() -> None:
    """Chiamata dal caricatore delle estensioni: importare i moduli basta a registrare handler, spec, comandi, condizioni e azioni di trigger."""
    from pachimud.api import character_state
    from pacco_esempio import commands, specs, spells, triggers  # noqa: F401
    from pacco_esempio.models import PaccoState

    character_state("pacco_esempio", PaccoState)  # `ch.ext["pacco_esempio"]`: caricato col personaggio, salvato solo se cambia
