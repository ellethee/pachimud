"""Estensione opzionale: le guerre di clan (`docs/guerre-di-clan.md`): un clan dichiara guerra a un altro, che accetta; dopo 48 ore (+-4) comincia e dura 24 ore
reali; ogni avversario ucciso vale 1 punto; vince chi ne ha di piu' (gloria ai due clan).

Si attiva con `extensions: [pachimud.extras.clan, pachimud.extras.clanwar]` in `pachimud.yaml` (serve l'estensione dei clan); i valori stanno in
`extension_settings: {clanwar: {...}}`. La tabella `clan_war` e' in `models.py` (`model_module`). Comando: `clanwar` (`clguerra`)."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione."""


def register() -> None:
    """Registra comandi e agganci (importare i moduli basta)."""
    from pachimud.extras.clanwar import commands  # noqa: F401
    from pachimud.extras.clanwar.setup import setup

    setup()
