"""L'estensione di esempio `examples/brew` (docs/esempio-brew.md), caricata come in un'installazione vera: `validate` la accetta, le ricette si trovano
anche senza visitare la loro zona e il comando distilla davvero."""

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from pachimud.character.character import Character
from pachimud.command.registry import COMMANDS
from pachimud.content.validate import validate_content
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.object.object import Object
from pachimud.registries import isolated

ROOT = Path(__file__).parent.parent
PACK = ROOT / "examples" / "brew"
MANDRAKE, WATER, POTION = 970551, 970552, 970553


class Screen:
    """Il giocatore finto: raccoglie i messaggi, tradotti in italiano dal traduttore vero del server."""

    language = "it"

    def __init__(self, srv: Any) -> None:
        self.srv = self.server = srv
        self.lines: list[str] = []

    def send_message(self, text: str) -> None:
        """Riceve un messaggio."""
        self.lines.append(text)

    def tell(self, *lines: str) -> None:
        """Riceve piu' righe."""
        self.lines.extend(lines)

    def t(self, key: str, **kwargs: Any) -> str:
        """Traduce con il codice del vero `Player`."""
        from pachimud.server.player import Player

        return Player.t(self, key, **kwargs)  # type: ignore[arg-type]


@pytest.fixture
def srv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """Un vero `PachimudServer` con l'estensione abilitata da una riga sola (`percorso:modulo`)."""
    from pachimud.server.pachimud_server import PachimudServer

    cfg = tmp_path / "cfg.yaml"
    cfg.write_text(f"start_room: 400001\ndatabase_url: 'sqlite+aiosqlite:///{tmp_path / 'x.db'}'\ndefinition_path: '{ROOT / 'definitions'}'\nextensions: ['pachimud.packs.classic', '{PACK}:brew_esempio']\n")
    monkeypatch.setattr(sys, "path", list(sys.path))
    with isolated():
        yield PachimudServer(cfg)
    for name in [n for n in sys.modules if n == "brew_esempio" or n.startswith("brew_esempio.")]:
        del sys.modules[name]


def hero(srv: Any, level: int = 10, mana: int = 50) -> Character:
    """Un personaggio vero, nella stanza di partenza."""
    pl = Screen(srv)
    ch = Character(srv=srv, name="Mira", race_id="human", race=srv.race_manager.races["human"], hit_points_current=40, hit_points_max=40, mana_current=mana, mana_max=50,
                   move_current=50, move_max=50, class_levels={"cleric": level}, player=pl)  # type: ignore[arg-type]
    ch.screen = pl
    ch.class_defs = {c: srv.class_manager.classes[c] for c in ch.class_levels}
    srv.zone_manager.load_zone_by_room(srv.cfg.start_room)
    srv.zone_manager.rooms[srv.cfg.start_room].enter(ch)
    return ch


def give(srv: Any, ch: Character, *vnums: int) -> None:
    """Mette nell'inventario un oggetto per ogni vnum."""
    for vnum in vnums:
        item = Object.from_proto(srv.object_manager.objects_protos[vnum])
        item.instance_id = srv.object_manager.get_next_instance_id()
        ch.take(item, check=False)


def said(ch: Character) -> list[str]:
    """Quanto ha ricevuto il giocatore di prova."""
    return ch.screen.lines  # type: ignore[attr-defined]


def test_validate_accepts_the_example_and_catches_a_broken_recipe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "path", list(sys.path))
    with isolated():
        monkeypatch.syspath_prepend(str(PACK))
        roots = [PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, PACK / "definitions"]
        assert [i for i in validate_content(roots, extensions=["brew_esempio"]).issues if i.level in ("error", "warning")] == []
        broken = tmp_path / "zones" / "rotta"
        broken.mkdir(parents=True)
        (broken / "zone.yaml").write_text("zone_id: rotta\nvnum: 9799\nname: Rotta\nbuilder: x\ndescription: x\nbottom_vnum: 979900\ntop_vnum: 979999\nreset_mode: NEVER\nprototypes_only: true\nenabled: true\n")
        (broken / "brew.yaml").write_text("recipes:\n  - {id: cura, name: x, ingredients: [1], result: 2}\n")
        codes = [i.code for i in validate_content([*roots, tmp_path], extensions=["brew_esempio"]).issues]
        assert "recipe-duplicate" in codes and "recipe-object-missing" in codes
    for name in [n for n in sys.modules if n == "brew_esempio" or n.startswith("brew_esempio.")]:
        del sys.modules[name]


def test_the_recipe_is_found_before_anyone_visits_its_zone(srv: Any) -> None:
    catalog = importlib.import_module("brew_esempio.commands").catalog  # il pacchetto e' sul percorso solo dopo che il server l'ha caricato

    assert not srv.zone_manager.rooms and "cura" in catalog(srv)


def test_brew_uses_up_the_ingredients_and_gives_the_potion(srv: Any) -> None:
    ch = hero(srv)
    COMMANDS["brew"](ch)
    assert any("cura" in line and "livello 5" in line for line in said(ch))
    give(srv, ch, MANDRAKE, MANDRAKE, WATER, WATER)
    COMMANDS["brew"](ch, "cura")
    assert sorted(i.vnum for i in ch.inventory) == [WATER, POTION] and ch.mana_current == 40
    assert "pozione di cura" in said(ch)[-1]


@pytest.mark.parametrize(("setup", "text"), [
    ({"level": 2}, "livello 5"),
    ({"mana": 3}, "abbastanza mana"),
    ({"give": []}, "mancano degli ingredienti"),
])
def test_brew_refuses_without_level_mana_or_ingredients(srv: Any, setup: dict[str, Any], text: str) -> None:
    ch = hero(srv, level=setup.get("level", 10), mana=setup.get("mana", 50))
    give(srv, ch, *setup.get("give", [MANDRAKE, MANDRAKE, WATER]))
    before = len(ch.inventory)
    COMMANDS["brew"](ch, "cura")
    assert text in said(ch)[-1].lower()
    assert len(ch.inventory) == before
