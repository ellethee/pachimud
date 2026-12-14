"""Estensione opzionale: la wilderness (manuale del giocatore 1.3.2, 14.2 e 5.17): blocchi di celle create su richiesta (`wild*.yaml`), mappa con la X nella stanza,
comandi `area`, `location` (`posizione`) e `surroundings` (`dintorni`), pacchetto GMCP `Wild.Info` e controlli di `validate` (`docs/wild.md`).

Si attiva con `extensions: [pachimud.extras.wild]` in `pachimud.yaml`; spenta, i file `wild*.yaml` non sono letti, non ci sono celle ne' i tre comandi (anche `area lista`,
che il manuale mette con la wild). La razza `wild_elf`, il flag di mob `STAY_SECTOR` e il settore `ROAD` sono nel nucleo. Nessuna tabella. Il blocco di prova e' in `examples/wild/`.
Schema per gli altri sistemi: `docs/estensioni-opzionali.md`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione."""


def register() -> None:
    """Registra comandi e agganci (importare i moduli basta)."""
    from pachimud.extras.wild import commands  # noqa: F401
    from pachimud.extras.wild.setup import setup

    setup()
