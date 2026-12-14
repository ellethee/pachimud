"""Estensione opzionale: le anime del Necromante (manuale del giocatore 5.2 e 11.6): `preleva anima` (e maggiore), `assorbi anime` (e maggiore),
`banchetto nero`, `riposo inviolato`, le lettere `%z`/`%Z` del prompt e `an`/`an_max` in `Char.Vitals`.

Si attiva con `extensions: [pachimud.extras.necromancer]` in `pachimud.yaml`; spenta, la classe Necromante, le sue magie e il prompt `%z` non esistono. La classe
(`definitions/classes/necromancer.yaml`) porta da sola le razze che la ammettono (`races`, `race_choices`) e i livelli delle magie di serie (`skills`): i file di razza
e di skill del nucleo non la nominano. Le anime stanno nella tabella `ext_necromancer` (`ch.ext["necromancer"]`). Resta nel nucleo il valore `souls` dei cadaveri. Schema per gli altri sistemi: `docs/estensioni-opzionali.md`."""

from pathlib import Path

definitions_path = Path(__file__).resolve().parent / "definitions"
"""Magie (`skills/`) dell'estensione."""


def register() -> None:
    """Registra gli handler delle magie, gli agganci al prompt e al GMCP e lo stato per personaggio (`ext_necromancer`)."""
    from pachimud.api import character_state, model_module
    from pachimud.extras.necromancer import spells  # noqa: F401
    from pachimud.extras.necromancer.models import NecromancerState
    from pachimud.extras.necromancer.setup import setup

    character_state("necromancer", NecromancerState)
    model_module("pachimud.extras.necromancer.models")
    setup()
