"""Estensione opzionale: le rune e gli oggetti runati (manuale del giocatore 7.8-7.12 e 10.1.3): `runes`, `runed` (`runati`), `sacrifice`
(`sacrifico`), `giverunes` e `runeobject` degli Immortali.

Si attiva con `extensions: [pachimud.extras.runes]` in `pachimud.yaml`; spenta, i comandi non esistono. Le rune stanno nella tabella `ext_runes` (`ch.ext["runes"]`). Restano nel nucleo il segno `state["runed"]`/`state["owner"]` degli oggetti (`Object.is_runed`, `character/equipment.py`: solo il proprietario usa l'oggetto, i mob
non lo raccolgono) e il flag `NO_RUNES`. Schema per gli altri sistemi: `docs/estensioni-opzionali.md`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione."""


def register() -> None:
    """Registra i comandi (importare il modulo basta) e lo stato per personaggio (`ext_runes`)."""
    from pachimud.api import character_state, model_module
    from pachimud.extras.runes import commands  # noqa: F401
    from pachimud.extras.runes.models import RunesState

    character_state("runes", RunesState)
    model_module("pachimud.extras.runes.models")
