"""Estensione opzionale: i clan: fondazione, livelli sociale e militare, diario, gloria, elezione dei Capiclan, canali `clurlo`/`cldico`,
mercenari di clan, e i comandi `clanlist` (`cllista`), `claninfo`, `clanleave`, `clanadd`, `clanmerc`, `clanremove`, `clanlevel`, `clantitle`, `clanvote`, `clanshout`, `clansay`,
`noclan`, `clandiary` e, per gli Immortali, `clanfound`/`clandisband`/`clanglory`.

Si attiva con `extensions: [pachimud.extras.clan]` in `pachimud.yaml`; spenta, non ci sono i comandi, nessuno viene sincronizzato col clan all'ingresso e non c'e' la manutenzione
all'avvio. Le tabelle `clan`, `clan_member`, `clan_diary` sono in `models.py` (dichiarate con `model_module`: `db init|upgrade|copy` le vedono con l'estensione accesa; la cancellazione del
personaggio toglie l'appartenenza con `character_deleter`). Restano nel nucleo i campi `Character.clan*` (stato a runtime), il flag `CLAN_ONLY` con `clan_id` degli oggetti, il campo `clan` dei mob (`same_clan`)
e la riga del `chi` del Capoclan. Schema: `docs/estensioni-opzionali.md`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione."""


def register() -> None:
    """Registra comandi e agganci (importare i moduli basta)."""
    from pachimud.extras.clan import commands, triggers  # noqa: F401
    from pachimud.extras.clan.setup import setup

    setup()
