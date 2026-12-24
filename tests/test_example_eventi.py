"""Lo strato `examples/eventi` (casa da gioco, faglia per le spedizioni, saggio dei draghi): sul mondo di serie, con le tre estensioni accese,
`validate` non trova errori ne' avvisi, e i vnum degli esempi stanno nella zona."""

from pathlib import Path
from fakes import NS as SimpleNamespace
from typing import Any

from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.content import validate_content
from pachimud.extras.expedition.schema import ExpeditionFile
from pachimud.config import load_yaml


ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "eventi"
EXTENSIONS = ["pachimud.extras.casino", "pachimud.extras.expedition", "pachimud.extras.dragonlore"]


def test_example_layer_validates_on_top_of_the_world() -> None:
    report = validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, ROOT / "definitions", EXAMPLE], extensions=EXTENSIONS)
    assert [i for i in report.issues if i.level in ("error", "warning")] == []


def test_example_expedition_rooms_are_in_the_zone() -> None:
    exp = load_yaml(EXAMPLE / "zones" / "estensioni" / "expedition.yaml", ExpeditionFile).expeditions[0]
    assert exp.id == "faglia" and {exp.room, *exp.rooms} <= set(range(970300, 970400))


def _server(*roots: Path) -> Any:
    """Un finto server con il vero `ZoneManager` sui `roots` (nessuna zona caricata: le stanze nascono quando qualcuno le visita)."""
    from pachimud.zone.manager import ZoneManager

    srv = SimpleNamespace(cfg=SimpleNamespace(definition_roots=list(roots)))
    srv.zone_manager = ZoneManager(srv=srv)
    return srv


def test_an_expedition_can_be_launched_before_anyone_visits_its_zone() -> None:
    from pachimud.extras.expedition import service

    srv = _server(PACKAGED_DEFINITIONS, EXAMPLE)
    assert 970303 not in srv.zone_manager.rooms
    assert "faglia" in service.catalog(srv)
    assert 970303 not in srv.zone_manager.rooms  # leggere il catalogo non carica le stanze


def test_a_joust_arena_is_found_before_anyone_visits_its_zone(tmp_path: Path) -> None:
    from pachimud.extras.joust import service

    zone = tmp_path / "zones" / "arena"
    zone.mkdir(parents=True)
    (zone / "zone.yaml").write_text((EXAMPLE / "zones" / "estensioni" / "zone.yaml").read_text())
    (zone / "joust.yaml").write_text("arenas:\n  - {id: foro, name: Il Foro, room_a: 970302, room_b: 970305}\n")
    srv = _server(PACKAGED_DEFINITIONS, tmp_path)
    assert "foro" in service.arenas(srv) and not srv.zone_manager.rooms
