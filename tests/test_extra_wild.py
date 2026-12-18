"""Estensione `pachimud.extras.wild` (manuale 1.3.2): schema, celle create su richiesta, mappa, comandi `area`/`posizione`/`dintorni`, `Wild.Info`, `chiamo` e `validate`; e, spenta, niente."""

import importlib
from collections.abc import Iterator
from pathlib import Path
from fakes import NS, command_yaml
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from pachimud import registries
from pachimud.command.registry import COMMANDS
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.content import validate_content
from pachimud.extras import wild as extension_module
from pachimud.extras.wild.blocks import WildBlock, cells_of
from pachimud.extras.wild.query import gmcp_info
from pachimud.extras.wild.schema import LoaderWildBlock, LoaderWildFile
from pachimud.hooks import AREA_INFOS, GMCP_PACKAGES, ROOM_VIEWS, ZONE_FILES, ZONE_LOADERS
from pachimud.zone.lazy_rooms import LazyRooms
from pachimud.zone.room.enums import Direction, SectorType
from pachimud.zone.enums import ZoneResetMode
from pachimud.zone.zone import Zone

from test_mob_alive import player, world  # noqa: F401 - fixture
from test_mounts import STABLE, horse_mob, make_mob  # noqa: F401

EXAMPLE = Path(__file__).parent.parent / "examples" / "wild" / "zones" / "RavnFjordWild" / "wild.yaml"
MODEL = {
    "block": 7, "name": "Prova",
    "terrains": {".": {"name": "Prato", "sector_type": "FIELD"}, "^": {"name": "Monte", "sector_type": "MOUNTAIN"}, "~": {"name": "Mare", "sector_type": "WATER_NOSWIM"}},
    "rows": ["..^", ".~.", "..."],
    "links": [{"x": 0, "y": 2, "direction": "SOUTH", "target_vnum": 55}],
}


@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima."""
    snap = registries.snapshot()
    for name in ("commands", "setup"):
        importlib.reload(importlib.import_module(f"pachimud.extras.wild.{name}"))
    extension_module.register()
    with command_yaml(extension_module):
        yield
    registries.restore(snap)


@pytest.fixture
def wild(world: Any) -> Any:  # noqa: F811
    """Un blocco 3 x 3 (vnum da 700000) con un ingresso in 0,2 verso la stanza 55, dentro un `RoomDict` come quello di `ZoneManager`."""
    rooms = LazyRooms()
    zone = Zone(zone_id="w", vnum=77, name="Lande", builder="T", difficulty="1-10")
    manager = NS(rooms=rooms, cfg=NS(room_name_color="c", room_description_color="d", exits_colors=None), zones={77: zone})
    block = WildBlock(LoaderWildBlock.model_validate(MODEL), zone, manager)
    cells_of(rooms).blocks[7] = block
    previous = world.srv.room
    world.srv.room = lambda vnum: rooms.get(vnum) or previous(vnum)  # `Creature.room` cerca la stanza per vnum
    return NS(rooms=rooms, block=block, zone=zone, manager=manager)


def at(world: Any, wild: Any, vnum: int) -> Any:  # noqa: F811
    """Un giocatore nella cella `vnum`."""
    hero = player(world, 1)
    hero.room = wild.rooms[vnum]
    return hero


def test_schema_rules() -> None:
    LoaderWildBlock.model_validate(MODEL)
    for bad in ({"rows": ["..", "..."]}, {"rows": ["..z", "...", "..."]}, {"terrains": {**MODEL["terrains"], "@": {"name": "x"}}},
                {"links": [{"x": 5, "y": 0, "target_vnum": 1}]}, {"rows": ["." * 51]}, {"block": 0}):
        with pytest.raises(ValidationError):
            LoaderWildBlock.model_validate({**MODEL, **bad})
    assert len(LoaderWildFile.model_validate(yaml.safe_load(EXAMPLE.read_text())).blocks) == 1


def test_cells_are_created_on_demand(wild: Any) -> None:
    rooms = wild.rooms
    assert len(rooms) == 0 and wild.block.vnum(2, 1) == 700000 + 201
    assert 700201 in rooms and len(rooms) == 1 and 700300 not in rooms and 600000 not in rooms and rooms.get(55) is None
    corner = rooms[700000]
    assert (corner.name, corner.sector_type, corner.ext["wild"], corner.zone_id) == ("Prato", SectorType.FIELD, (7, 0, 0), 77)
    assert set(corner.exits) == {Direction.EAST, Direction.SOUTH}  # l'angolo nord-ovest: niente nord ne' ovest
    assert corner.exits[Direction.EAST].target_room is rooms[700100] and rooms[700100] is rooms.get(700100)
    middle = rooms[700101]
    assert middle.sector_type == SectorType.WATER_NOSWIM and set(middle.exits) == set(STEPS_ALL)
    assert len(rooms) == 4 and wild.zone.rooms[700000] is corner and wild.block.cell(700909) is None


STEPS_ALL = (Direction.NORTH, Direction.EAST, Direction.SOUTH, Direction.WEST)


def test_link_and_map(wild: Any) -> None:
    cell = wild.rooms[700002]  # x=0, y=2: l'ingresso, e il suo terreno e' un prato
    assert cell.exits[Direction.SOUTH].target_vnum == 55 and "Prato" == cell.name
    assert wild.block.symbol(0, 2) == "@" and wild.block.symbol(9, 9) == " " and wild.block.symbol(2, 0) == "^"
    assert wild.block.render(1, 1, (1, 1)) == ["..^", ".X.", "@.."]
    assert wild.block.render(0, 0, (1, 1)) == ["", " X.", " .~"]  # fuori mappa: spazi (a destra tagliati)


def test_wild_info_sectors(wild: Any) -> None:
    assert gmcp_info(wild.rooms[700101]) == {"stanza_in_wild": 1, "settore": 1, "numero": 12}
    big = LoaderWildBlock.model_validate({**MODEL, "block": 8, "rows": ["." * 25] * 12, "links": []})
    block = WildBlock(big, wild.zone, wild.manager)
    assert block.info(0, 0) == (1, 1) and block.info(24, 11) == (6, 15) and block.info(10, 10) == (5, 1)
    assert gmcp_info(NS(ext={})) == {"stanza_in_wild": 0, "settore": 0, "numero": 0}


def test_show_has_the_map(wild: Any, world: Any) -> None:  # noqa: F811
    hero = at(world, wild, 700101)
    text = wild.rooms[700101].show(hero, brief=True)
    assert "Mare" in text and "X" in text and "@" in text


def test_commands(wild: Any, world: Any) -> None:  # noqa: F811
    world.srv.zone_manager = NS(zones={77: wild.zone, 9: Zone(zone_id="p", vnum=9, name="Proto", prototypes_only=True)})
    hero = at(world, wild, 700101)
    area = COMMANDS["area"]
    area(hero, "lista")
    assert hero.said[0].startswith("commands.explore.area.list.header") and "Lande" in hero.said[1] and "Proto" not in " ".join(hero.said) and len(hero.said) == 2
    hero.said.clear()
    area(hero, "info")
    assert hero.said == ["commands.wild.area.info.wild"]
    hero.said.clear()
    area(hero)
    assert hero.said == ["commands.explore.area.usage"]
    hero.said.clear()
    COMMANDS["location"](hero)
    assert hero.said == ["commands.wild.location.wild"] and COMMANDS["posizione"] is COMMANDS["location"]
    hero.said.clear()
    hero.room = wild.rooms[700001]  # vicino all'ingresso: un'area in vista
    COMMANDS["surroundings"](hero)
    assert hero.said[0] == "commands.wild.surroundings.header" and len(hero.said) == 1 + 3 + 1 and hero.said[-1] == "commands.wild.surroundings.area"
    assert COMMANDS["dintorni"] is COMMANDS["surroundings"]
    hero.said.clear()
    hero.room = world.rooms[1]  # fuori dalla wild
    COMMANDS["surroundings"](hero)
    assert hero.said == ["commands.wild.surroundings.not_wild"]
    hero.said.clear()
    world.rooms[1].zone, world.rooms[1].rooms = None, wild.rooms
    COMMANDS["location"](hero)
    COMMANDS["area"](hero, "info")
    assert hero.said == ["commands.wild.location.none", "commands.explore.area.info.none"]
    hero.said.clear()
    world.rooms[1].zone = Zone(zone_id="z", vnum=3, name="Borgo", builder="Ann", reset_mode=ZoneResetMode.EMPTY, civilized=True)
    COMMANDS["area"](hero, "i")
    assert hero.said == ["commands.explore.area.info.zone", "commands.explore.area.info.level", "commands.explore.area.info.reset.empty",
                         "commands.explore.area.info.language.common", "commands.explore.area.info.author"]


def test_steed_call_works_in_the_wild(wild: Any, world: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    from pachimud.mount import personal

    srv = world.srv
    monkeypatch.setattr(personal, "now", lambda: 1_000_000.0)
    srv.mob_manager = NS(mobs=srv.mobs, mobs_protos={61: NS(short_description="un destriero", keywords="destriero cavallo", level=10)},
                         get_new_instance=lambda v: make_mob(world, 1, name="Destriero", race_id="horse", vnum=v))
    hero = player(world, 1)
    hero.personal_mounts = {"owned": [{"mob": 61, "name": "", "color": "brown", "dead": False, "parked": None, "hp": None, "mv": None}], "active": None}
    say = lambda *w: (hero.said.clear(), COMMANDS[w[0]](hero, *w[1:]), list(hero.said))[2]  # noqa: E731
    assert say("steed", "call", "destriero") == ["commands.mounts.steed.call.not_here"]
    hero.room = wild.rooms[700101]
    assert say("steed", "call", "destriero")[-1] == "commands.mounts.steed.call.arrived" and hero.active_mount.room is hero.room


def test_validate_wild(tmp_path: Path) -> None:
    zone = tmp_path / "zones" / "wz"
    zone.mkdir(parents=True)
    (zone / "zone.yaml").write_text("zone_id: wz\nvnum: 7500\nname: wz\nbuilder: t\nbottom_vnum: 700000\ntop_vnum: 800200\n")
    (zone / "rooms.yaml").write_text("rooms:\n  - {vnum: 700000, name: R, description: d, sector_type: CITY, exits: {north: {target_vnum: 700000}}}\n"
                                     "  - {vnum: 700001, name: R2, description: d, sector_type: CITY, exits: {north: {target_vnum: 800101}}}\n")
    block = {"name": "B", "terrains": {".": {"name": "P", "flags": ["NOPE"]}}, "rows": ["..", ".."]}
    (zone / "wild.yaml").write_text(yaml.safe_dump({"blocks": [
        {**block, "block": 8, "links": [{"x": 0, "y": 0, "target_vnum": 700000}, {"x": 1, "y": 0, "target_vnum": 1}]},
        {**block, "block": 8},
        {**block, "block": 9, "terrains": {".": {"name": "P"}}},
    ]}))
    codes = [i.code for i in validate_content([PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS, tmp_path]).issues]
    assert codes.count("wild-duplicate") == 1 and codes.count("wild-link-target-missing") == 1 and codes.count("wild-flag-unknown") == 2
    assert codes.count("wild-link-no-return") == 1 and codes.count("wild-no-links") == 2 and codes.count("wild-range") == 1
    assert "exit-target-missing" not in codes  # 800101 e' una cella del blocco 8 (x=1, y=1), non una stanza scritta in un file


def test_zone_manager_loads_the_example_block(monkeypatch: pytest.MonkeyPatch) -> None:
    """`ZoneManager.get` carica la zona dal vnum di una cella: l'ingresso c'e' subito, le altre celle nascono quando servono."""
    from pachimud.zone.manager import ZoneManager

    root = EXAMPLE.parents[2]
    srv = NS(cfg=NS(definition_roots=[PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS, root.parents[1] / "definitions", root]), object_manager=NS(load_zone_objects=lambda z: None),
             mob_manager=NS(load_zone_mobs=lambda z: None))
    zm = ZoneManager(srv=srv)
    monkeypatch.setattr(ZoneManager, "reset_zone", lambda self, zone, first=False: None)
    entry = zm.get(2500209)
    assert entry.ext["wild"] == (25, 2, 9) and entry.exits[Direction.SOUTH].target_vnum == 400018 and entry.zone is zm.zones[401]
    assert [v for v in zm.rooms if v >= 2500000] == [2500209]  # una sola cella in memoria
    assert zm.get(2500208).sector_type == SectorType.FIELD and zm.get(2500909).sector_type == SectorType.WATER_NOSWIM
    assert zm.get(2500210).is_void and len([v for v in zm.rooms if v >= 2500000]) == 3


def test_switched_off_nothing_exists(wild: Any, world: Any) -> None:  # noqa: F811
    registries.unregister_module("pachimud.extras.wild")
    assert not {"location", "posizione", "surroundings", "dintorni"} & COMMANDS.keys() and "area" in COMMANDS  # `area` e' del nucleo
    assert not AREA_INFOS
    assert "wild" not in ZONE_FILES and "Wild.Info" not in GMCP_PACKAGES and not [k for k in ZONE_LOADERS if "wild" in k] and not ROOM_VIEWS
    hero = at(world, wild, 700101)
    assert "X" not in wild.rooms[700101].show(hero, brief=True)  # senza l'estensione nessuna mappa


def test_example_block_validates_on_top_of_the_world() -> None:
    """Lo strato `examples/wild` (blocco di prova + uscita nord del sentiero) sul mondo: nessun errore di `validate`."""
    root = EXAMPLE.parents[2]
    report = validate_content([PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS, root.parents[1] / "definitions", root])
    assert [i for i in report.issues if i.level == "error"] == []


def test_blocchi_contigui_e_diagonali(wild: Any) -> None:
    east = WildBlock(LoaderWildBlock.model_validate({**MODEL, "block": 8, "links": [], "neighbors": {"WEST": 7}}), wild.zone, wild.manager)
    wild.block.model.neighbors = {"EAST": 8}
    wild.rooms.ext["wild"].blocks[8] = east
    edge = wild.rooms[700200]  # x=2, y=0: il bordo est del blocco 7
    assert edge.exits[Direction.EAST].target_vnum == 800000 and wild.rooms[800000].exits[Direction.WEST].target_vnum == 700200
    assert set(edge.extra_exits) == {"southwest", "southeast"} and edge.extra_exits["southeast"].target_vnum == 800001
    assert wild.block.symbol(3, 0) == "." and wild.block.symbol(3, -1) == " "


def test_un_passo_in_diagonale(world: Any, wild: Any) -> None:  # noqa: F811
    from pachimud.command.movement import move

    hero = player(world, 1, name="Eroe")
    hero.player.show_room = lambda **k: None
    hero.room = wild.rooms[700000]
    move(hero, "southeast")  # la cella 1,1 e' acqua profonda: serve una barca
    assert hero.room is wild.rooms[700000] and hero.said[-1] == "commands.movement.move.errors.need_boat"
    hero.room = wild.rooms[700100]
    move(hero, "southwest")
    assert hero.room is wild.rooms[700001]


def test_strada_e_terreno_dei_mob() -> None:
    from pachimud.config.balance import balance

    assert set(balance.movement_cost) == set(SectorType.__members__) and balance.movement_cost["ROAD"] == balance.movement_cost["CITY"]


def test_i_mob_casuali_tornano_fino_al_tetto(wild: Any) -> None:
    from pachimud.extras.wild.spawn import spawn_wild

    model = {**MODEL, "block": 7, "terrains": {**MODEL["terrains"], "^": {**MODEL["terrains"]["^"], "spawns": [{"mob": 5, "max": 3}]}}}
    wild.rooms.ext["wild"].blocks[7] = WildBlock(LoaderWildBlock.model_validate(model), wild.zone, wild.manager)
    mobs: dict[int, Any] = {}

    def new(vnum: int) -> Any:
        mob: Any = type("M", (), {})()
        mob.vnum, mob.instance_id, mob.ext, mob.where = vnum, len(mobs) + 1, {}, None
        mob.move_to_room = lambda v, mob=mob: setattr(mob, "where", v)
        mobs[mob.instance_id] = mob
        return mob

    srv = NS(zone_manager=NS(rooms=wild.rooms), mob_manager=NS(mobs=mobs, get_new_instance=new))
    spawn_wild(srv)
    spawn_wild(srv)
    assert len(mobs) == 3 and {m.where for m in mobs.values()} == {700200}  # l'unica cella di monte
