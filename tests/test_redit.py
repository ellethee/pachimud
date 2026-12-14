"""Editor delle stanze da gioco (`redit`): modifiche ai `rooms*.yaml` con commenti conservati, controllo dello schema, scavo, stanze nuove e ricarica."""

from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud.command import redit as redit_module
from pachimud.command.registry import COMMANDS
from pachimud.config import load_yaml
from pachimud.zone import editor
from pachimud.zone.room.schema.loader_room import LoaderRoomsFile
from pachimud.zone.zone import Zone

ROOMS = """# le stanze della prova
rooms:
  - vnum: 10
    name: Piazza
    description: |-
      Una piazza.
    sector_type: CITY   # commento in riga
    exits:
      north:
        target_vnum: 11
        keywords: porta
  - vnum: 11
    name: Vicolo
    description: Un vicolo.
"""


@pytest.fixture
def world(tmp_path: Path) -> Any:
    """Una zona 10-14 con due stanze, un manager che registra le ricariche e un immortale nella stanza 10."""
    (tmp_path / "rooms.yaml").write_text(ROOMS, encoding="utf-8")
    zone = Zone(zone_id="t", vnum=1, name="T", bottom_vnum=10, top_vnum=14, path=str(tmp_path))
    reloaded: list[Zone] = []
    manager = NS(rooms={}, reload_zone=reloaded.append)
    for vnum in (10, 11):
        room = NS(vnum=vnum, zone=zone, manager=manager)
        manager.rooms[vnum] = room
        zone.rooms[vnum] = room  # type: ignore[assignment]
    said: list[str] = []
    ch = NS(room=manager.rooms[10], t=lambda k, **kw: k, message=said.append, levels={"warrior": 60}, level=60, position=8)
    return NS(zone=zone, ch=ch, said=said, reloaded=reloaded, file=tmp_path / "rooms.yaml", manager=manager)


def run(w: Any, *words: str) -> str:
    """Esegue `redit` e ritorna l'ultimo messaggio."""
    COMMANDS["redit"](w.ch, *words)
    return w.said[-1]


def rooms(w: Any) -> dict[int, Any]:
    """Le stanze del file, validate dallo schema."""
    return {r.vnum: r for r in load_yaml(w.file, LoaderRoomsFile).rooms}


def test_name_description_sector_keep_comments_and_leave_a_backup(world: Any) -> None:
    w = world
    assert run(w, "nome", "Piazza", "Grande") == "commands.admin.redit.done"
    assert run(w, "desc", "Una", "piazza", "vasta.") == "commands.admin.redit.done"
    assert run(w, "desc+", "Ci", "sono", "bancarelle.") == "commands.admin.redit.done"
    assert run(w, "settore", "field") == "commands.admin.redit.done"
    r = rooms(w)[10]
    assert (r.name, r.sector_type) == ("Piazza Grande", "FIELD") and r.description == "Una piazza vasta.\n\nCi sono bancarelle."
    text = w.file.read_text(encoding="utf-8")
    assert "# le stanze della prova" in text and "# commento in riga" in text
    assert w.file.with_name("rooms.yaml.bak").exists() and len(w.reloaded) == 4 and w.reloaded[0] is w.zone


def test_invalid_changes_leave_the_file_untouched(world: Any) -> None:
    w = world
    before = w.file.read_text(encoding="utf-8")
    assert run(w, "settore", "lava") == "commands.admin.redit.errors.bad_sector"
    assert run(w, "flag", "nonesiste") == "commands.admin.redit.errors.bad_flag"
    assert run(w, "uscita", "zz", "11") == "commands.admin.redit.errors.bad_direction"
    assert run(w, "uscita", "south", "-") == "commands.admin.redit.errors.no_exit"
    assert run(w, "nome") == "commands.admin.redit.usage" and w.file.read_text(encoding="utf-8") == before and not w.reloaded


def test_flags_toggle_and_exits_and_extras(world: Any) -> None:
    w = world
    run(w, "flag", "no_mob")
    assert "NO_MOB" in rooms(w)[10].flags
    run(w, "flag", "no_mob")
    assert not rooms(w)[10].flags
    run(w, "uscita", "est", "11")
    run(w, "uscita", "north", "-")
    assert set(rooms(w)[10].exits) == {"EAST"} and rooms(w)[10].exits["EAST"].target_vnum == 11
    run(w, "extra", "insegna", "=", "Una", "vecchia", "insegna.")
    assert [(e.keywords, e.text) for e in rooms(w)[10].extra_descriptions] == [("insegna", "Una vecchia insegna.")]
    run(w, "extra", "insegna", "-")
    assert rooms(w)[10].extra_descriptions == []


def test_dig_creates_the_room_with_both_exits_or_links_an_existing_one(world: Any) -> None:
    w = world
    assert run(w, "scava", "south") == "commands.admin.redit.done"
    r = rooms(w)
    assert r[12].exits["NORTH"].target_vnum == 10 and r[10].exits["SOUTH"].target_vnum == 12  # 12: il primo vnum libero
    run(w, "scava", "east", "11")  # stanza esistente: solo i collegamenti
    r = rooms(w)
    assert r[10].exits["EAST"].target_vnum == 11 and r[11].exits["WEST"].target_vnum == 10


def test_create_checks_zone_range_and_duplicates(world: Any) -> None:
    w = world
    assert run(w, "crea", "13", "Cantina") == "commands.admin.redit.done" and rooms(w)[13].name == "Cantina"
    assert run(w, "crea", "13", "Altra") == "commands.admin.redit.errors.exists"
    assert run(w, "crea", "99", "Lontana") == "commands.admin.redit.errors.out_of_zone"
    assert editor.free_vnum(w.zone) == 12
    assert "crea" in redit_module.SUBS


def test_wildlink_sets_the_entrance_of_a_cell(world: Any, tmp_path: Path) -> None:
    """`wildlink` aggiunge (o cambia) l'ingresso x,y del blocco nel `wild*.yaml` e ricarica la zona."""
    from pachimud.extras.wild import commands as wild_commands

    wild = tmp_path / "wild.yaml"
    wild.write_text("blocks:\n  - block: 1\n    name: B\n    terrains: {'.': {name: Prato}}\n    rows: ['...', '...']\n", encoding="utf-8")
    world.manager.zones = {1: world.zone}
    said = world.said
    wild_commands.wildlink(world.ch, "1", "2", "1", "south")
    assert said[-1] == "commands.wild.wildlink.done" and world.reloaded == [world.zone]
    wild_commands.wildlink(world.ch, "1", "2", "1", "east")  # stessa cella: si cambia, non si duplica
    from pachimud.extras.wild.schema import LoaderWildFile

    links = load_yaml(wild, LoaderWildFile).blocks[0].links
    assert [(link.x, link.y, link.direction, link.target_vnum) for link in links] == [(2, 1, "EAST", 10)]
    wild_commands.wildlink(world.ch, "9", "0", "0")
    assert said[-1] == "commands.wild.wildlink.no_block"
    wild_commands.wildlink(world.ch, "1", "7", "0")  # fuori dalla griglia 3x2: lo schema lo rifiuta
    assert said[-1] == "commands.wild.wildlink.invalid" and len(load_yaml(wild, LoaderWildFile).blocks[0].links) == 1
