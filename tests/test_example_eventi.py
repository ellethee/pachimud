"""Lo strato `examples/eventi` (casa da gioco, faglia per le spedizioni, saggio dei draghi): sul mondo di serie, con le tre estensioni accese,
`validate` non trova errori ne' avvisi, e i vnum degli esempi stanno nella zona."""

from pathlib import Path

from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.content import validate_content
from pachimud.extras.expedition.schema import ExpeditionFile
from pachimud.config import load_yaml


ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "eventi"
EXTENSIONS = ["pachimud.extras.casino", "pachimud.extras.expedition", "pachimud.extras.dragonlore"]


def test_example_layer_validates_on_top_of_the_world() -> None:
    report = validate_content([PACKAGED_DEFINITIONS, ROOT / "definitions", EXAMPLE], extensions=EXTENSIONS)
    assert [i for i in report.issues if i.level in ("error", "warning")] == []


def test_example_expedition_rooms_are_in_the_zone() -> None:
    exp = load_yaml(EXAMPLE / "zones" / "estensioni" / "expedition.yaml", ExpeditionFile).expeditions[0]
    assert exp.id == "faglia" and {exp.room, *exp.rooms} <= set(range(970300, 970400))
