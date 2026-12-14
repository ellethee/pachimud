"""Estensione opzionale: il mercato: ruoli, punti mercato, raccolta, produzione con ricette, bancarella, inserzioni,
compravendita, donazioni, licenza di Mercante, comando `market` (`mercato`) con le sue azioni; campo `market:` degli oggetti (`proto.ext["market"]`).

Si attiva con `extensions: [pachimud.extras.market]` in `pachimud.yaml`; spenta, non c'e' il comando, il campo `market:` e' una chiave sconosciuta (`unknown-key`) e le materie
prime si prendono con `take`. Lo stato dei personaggi sta nella tabella `ext_market` (`ch.ext["market"]`). Restano nel nucleo i tipi di oggetto `RAW_MATERIAL`/`PROCESSED_MATERIAL`/
`CRAFTED`/`MERCHANT` e il flag di stanza `MARKET_STALLS`. Schema: `docs/estensioni-opzionali.md`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Cataloghi it/en dell'estensione."""


def register() -> None:
    """Registra comandi e agganci (importare i moduli basta) e lo stato per personaggio (`ext_market`)."""
    from pachimud.api import character_state, model_module
    from pachimud.extras.market import commands  # noqa: F401
    from pachimud.extras.market.models import MarketState
    from pachimud.extras.market.setup import setup

    character_state("market", MarketState)
    model_module("pachimud.extras.market.models")
    setup()
