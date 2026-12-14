"""Estensione opzionale: le invasioni di zona (manuale del giocatore 9.9, pp. 162-164): calendario del giorno reale, invasori, scalpi, comando
`invasions` (`invasioni`), mastro fabbro (`spec: fabbro`), pacchetto GMCP `Invasion.Info` e controlli di `validate` sui file `invasion*.yaml`.

Si attiva con `extensions: [pachimud.extras.invasion]` in `pachimud.yaml`; spenta, le zone non vengono invase e i file `invasion*.yaml` sono "non letti".
Gli scalpi stanno nella tabella `ext_invasion` (`ch.ext["invasion"]`). Restano nel nucleo la sezione `invasions:` della configurazione (`InvasionsConfig`) e gli obiettivi `invasion_defences`/`scalps_taken`. Schema: `docs/estensioni-opzionali.md`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione."""


def register() -> None:
    """Registra comandi, spec, agganci (importare i moduli basta) e lo stato per personaggio (`ext_invasion`)."""
    from pachimud.api import character_state, model_module
    from pachimud.extras.invasion import commands, specs  # noqa: F401
    from pachimud.extras.invasion.models import InvasionState
    from pachimud.extras.invasion.setup import setup

    character_state("invasion", InvasionState)
    model_module("pachimud.extras.invasion.models")
    setup()
