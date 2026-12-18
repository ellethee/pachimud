"""Contenuti di serie: i mob e gli oggetti che le magie evocano esistono in una installazione nuova."""

import logging
from pathlib import Path

import pytest

from pachimud.config.loader import load_yaml
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.skill.summoning import referenced_mob_vnums


@pytest.fixture
def fresh_server(tmp_path: Path):
    """Un server con i soli contenuti di serie (`definition_path` vuoto)."""
    from pachimud.server.pachimud_server import PachimudServer

    cfg = tmp_path / "cfg.yaml"
    (tmp_path / "empty").mkdir()
    cfg.write_text(f"start_room: 400001\ndatabase_url: 'sqlite+aiosqlite:///{tmp_path / 'x.db'}'\ndefinition_path: '{tmp_path / 'empty'}'\nextensions: [pachimud.packs.classic]\n")
    srv = PachimudServer(cfg)
    srv.zone_manager.load_zones()
    return srv


def test_every_summoned_vnum_exists_in_the_default_content(fresh_server) -> None:
    vnums = referenced_mob_vnums(fresh_server.cfg.definition_roots)
    assert len(vnums) > 100
    assert vnums <= set(fresh_server.mob_manager.mobs_protos)
    conjures = load_yaml(CLASSIC_DEFINITIONS / "skills" / "conjure_elemental.yaml", dict)["conjures"]
    assert {c["item"] for c in conjures.values()} <= set(fresh_server.object_manager.objects_protos)


def test_default_summons_load_as_instances_without_warnings(fresh_server, caplog) -> None:
    with caplog.at_level(logging.WARNING):
        for vnum in sorted(referenced_mob_vnums(fresh_server.cfg.definition_roots)):
            mob = fresh_server.mob_manager.get_new_instance(vnum)
            assert mob is not None and mob.level > 0 and mob.race_id in fresh_server.race_manager.races
    assert not [r for r in caplog.records if "razza sconosciuta" in r.getMessage()]


def test_the_prototype_zone_has_no_rooms_and_is_never_a_room_zone(fresh_server) -> None:
    zone = next(z for z in fresh_server.zone_manager.zones.values() if z.prototypes_only)
    assert not zone.rooms and zone.reset_mode.name == "NEVER"
    assert fresh_server.zone_manager.load_zone_by_room(0) is None  # nessuna stanza cade nella zona di soli prototipi


def test_find_food_water_and_carve_objects_exist_in_the_default_content(fresh_server) -> None:
    creates = {load_yaml(CLASSIC_DEFINITIONS / "skills" / f"{s}.yaml", dict)["creates"] for s in ("find_food", "find_water")}
    assert creates <= set(fresh_server.object_manager.objects_protos)
