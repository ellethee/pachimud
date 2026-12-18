"""Estensione opzionale: la classe Psionico e i suoi poteri (`mind`, `doorway`, `portal`, `summon`, `canibalize`, `flame`, `aura`, `great`, `blast`,
`hypnotize`, `scry`, `psinvis`, `adrenalize`, `meditate`, `shield`, `esp`): 18 poteri che si lanciano con `mind` e 15 abilita'.

Si attiva con `extensions: [pachimud.extras.psionic]` in `pachimud.yaml`; spenta, la classe, le sue abilita' e i suoi comandi non esistono.
La classe (`definitions/classes/psi.yaml`) porta da sola le razze che la ammettono (`races`, `race_choices`) e i livelli delle abilita' di serie
(`skills`); il flag `ANTI_PSIONIST`, la classe in `anti_classes` e le combinazioni dell'obiettivo SPERIMENTATORE stanno nei suoi `tables/`. Nel
nucleo resta la capacita' di classe `psionic` (chi la ha lancia con `mind`, non con `cast`: `skill/casting.py`), che altre classi possono avere.
I numeri di gioco (il dado di `psi strength`) sono in `definitions/tables/psionic.yaml`. Schema per gli altri sistemi: `docs/estensioni-opzionali.md`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Classe, abilita' e poteri (`skills/`), alias dei comandi, cataloghi e testi dell'estensione."""


def register() -> None:
    """Registra i comandi (`commands`) e gli handler dei poteri (`powers`)."""
    from pachimud.extras.psionic import commands, powers  # noqa: F401
