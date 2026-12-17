"""Estensione `pachimud.extras.gather`: giacimenti per stanza e per terreno, probabilita', scorta e rinascita, attesa, comando e obiettivo."""

import importlib
from collections.abc import Iterator
from pathlib import Path
from random import Random
from fakes import NS, command_yaml
from typing import Any

import pytest
from pydantic import ValidationError

from pachimud import registries
from pachimud.config.loader import load_yaml
from pachimud.extras import gather as extension_module
from pachimud.extras.gather import service
from pachimud.extras.gather.schema import Deposit, GatherFile
from pachimud.object.schema.loader_object import GenericProto
from pachimud.zone.room.enums import SectorType


@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima e le scorte si svuotano."""
    snap = registries.snapshot()
    importlib.reload(importlib.import_module("pachimud.extras.gather.commands"))
    importlib.reload(importlib.import_module("pachimud.extras.gather.setup"))
    extension_module.register()
    with command_yaml(extension_module):
        yield
    registries.restore(snap)
    service.STOCKS.clear()


def _deposit(**kw: Any) -> Deposit:
    data = {"id": "bosco", "sectors": ["FOREST"], "yields": [{"vnum": 7}], "chance": 100, "stock": 2, "respawn": 100, "wait": 4, "move": 3} | kw
    return Deposit.model_validate(data)


def _world(dep: Deposit, sector: SectorType = SectorType.FOREST, room: int = 5, carry: bool = True) -> tuple[Any, Any]:
    """(manager, personaggio finto) in una stanza di terreno `sector`."""
    manager = NS(rooms=NS(ext={"gather": {dep.id: dep}}))
    proto = GenericProto(vnum=7, keywords="erba", short_description="un'erba", long_description="erba", object_type="RAW_MATERIAL", wear_flags=["TAKE"])
    objects = NS(objects_protos={7: proto}, get_next_instance_id=lambda: 1)
    ch = NS(room=NS(vnum=room, sector_type=sector), move_current=20, wait_until=0.0, inventory=[], srv=NS(object_manager=objects, cfg=None))
    ch.take = lambda item: carry and (ch.inventory.append(item) or True)
    return manager, ch


def test_schema_requires_a_place_and_valid_sectors() -> None:
    with pytest.raises(ValidationError):
        Deposit.model_validate({"id": "x", "yields": [{"vnum": 1}]})
    with pytest.raises(ValidationError):
        _deposit(sectors=["NOWHERE"])


def test_sample_zone_file_is_valid() -> None:
    path = Path(__file__).resolve().parent.parent / "examples/gather/zones/raccolta/gather.yaml"
    assert {d.id for d in load_yaml(path, GatherFile).deposits} == {"cava_di_ferro", "bosco", "prati"}


def test_deposit_by_sector_and_by_room() -> None:
    by_room, by_sector = _deposit(id="a", sectors=[], rooms=[5]), _deposit(id="b")
    manager = NS(rooms=NS(ext={"gather": {"a": by_room, "b": by_sector}}))
    assert service.deposit_for(manager, NS(vnum=5, sector_type=SectorType.CITY)) is by_room
    assert service.deposit_for(manager, NS(vnum=9, sector_type=SectorType.FOREST)) is by_sector
    assert service.deposit_for(manager, NS(vnum=9, sector_type=SectorType.CITY)) is None


def test_found_costs_move_and_wait_and_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    counted: list[str] = []
    monkeypatch.setattr(service.objectives, "add", lambda ch, counter, *a, **k: counted.append(counter))
    manager, ch = _world(_deposit())
    assert service.gather(ch, manager)[0] == "found"
    assert (ch.move_current, len(ch.inventory), counted) == (17, 1, ["raw_gathered"])
    assert ch.wait_until > 0


def test_miss_costs_but_keeps_stock() -> None:
    dep = _deposit(chance=1)
    manager, ch = _world(dep)

    class Never(Random):
        def randrange(self, *a: Any, **k: Any) -> int:
            return 99

    assert service.gather(ch, manager, Never())[0] == "miss"
    assert (ch.move_current, service.left(dep, 5)) == (17, 2)


def test_stock_runs_out_and_regrows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service.objectives, "add", lambda *a, **k: None)
    dep = _deposit()
    manager, ch = _world(dep)
    assert [service.gather(ch, manager, now=10.0)[0] for _ in range(3)] == ["found", "found", "empty"]
    assert service.gather(ch, manager, now=109.0)[0] == "empty"
    assert service.gather(ch, manager, now=111.0)[0] == "found"  # rinata: scorta di nuovo piena
    assert service.left(dep, 5, now=111.0) == 1
    other = _world(dep, room=6)[1]
    assert service.gather(other, manager, now=10.0)[0] == "found"  # un'altra stanza dello stesso terreno ha la sua scorta


def test_refusals(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service.objectives, "add", lambda *a, **k: None)
    dep = _deposit()
    manager, ch = _world(dep, SectorType.CITY)
    assert service.gather(ch, manager)[0] == "none"
    manager, ch = _world(dep)
    ch.move_current = 1
    assert service.gather(ch, manager)[0] == "tired"
    manager, ch = _world(dep, carry=False)
    assert service.gather(ch, manager)[0] == "heavy"
    assert service.left(dep, 5) == 2  # non portato: la scorta non cala


def test_command_is_registered_with_alias_and_reports(monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.character.character import Character
    from pachimud.extras.gather import commands

    assert "raccogli" in commands.gather.aliases
    said: list[str] = []
    ch = Character.__new__(Character)
    monkeypatch.setattr(service, "gather", lambda ch, manager: ("found", NS(short_description="un'erba")))
    monkeypatch.setattr(Character, "srv", NS(zone_manager=None), raising=False)
    monkeypatch.setattr(Character, "t", lambda self, key, **kw: f"{key} {kw.get('object', '')}".strip(), raising=False)
    monkeypatch.setattr(Character, "message", lambda self, text: said.append(text), raising=False)
    commands.gather(ch)
    assert said == ["commands.gather.found un'erba"]


def test_objective_row_uses_the_counter() -> None:
    from pachimud import objectives

    obj = next(o for o in objectives.OBJECTIVES if o.counter == service.COUNTER)
    assert obj.target == 200
