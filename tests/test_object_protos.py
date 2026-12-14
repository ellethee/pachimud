"""Prototipi degli oggetti: un tipo `ObjectType` per classe, valori con nome."""

from pathlib import Path
from typing import cast

import pytest
from pydantic import ValidationError

from pachimud.config.loader import load_yaml
from pachimud.object.enums import ObjectType
from pachimud.object.schema.loader_object import (
    ObjectProto,
    LoaderObjectsFile,
    PortalProto,
    WeaponProto,
)

BASE = {"vnum": 1, "keywords": "x", "short_description": "x", "long_description": "x"}


def _parse(**kw) -> LoaderObjectsFile:
    return LoaderObjectsFile.model_validate({"objects": [{**BASE, **kw}]})


def test_every_object_type_has_a_proto() -> None:
    for t in ObjectType:
        _parse(object_type=t.name)  # niente ValidationError: il tipo e' coperto da una classe


def test_weapon_uses_named_values() -> None:
    w = _parse(object_type="WEAPON", dice_count=2, die_size=6).objects[0]
    assert isinstance(w, WeaponProto) and (w.dice_count, w.die_size, w.weapon_type) == (2, 6, 3)


def test_wrong_field_for_type_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _parse(object_type="LIGHT", armor_class=3)
    with pytest.raises(ValidationError):
        _parse(object_type="WEAPON", value_0=2)  # vecchio layout tbaMUD
    with pytest.raises(ValidationError):
        _parse(object_type="TRASH", affects={str(i): 1 for i in range(6)})


def test_ravnfjord_objects_load() -> None:
    f = load_yaml(Path("definitions/zones/RavnFjord/objects.yaml"), LoaderObjectsFile)
    assert isinstance(f.objects[0], WeaponProto) and f.objects[0].dice_count == 2


def test_tipi_e_metadati_estesi() -> None:
    portal = cast(PortalProto, _parse(object_type="PORTAL", duration=24, destination=3001).objects[0])
    assert portal.destination == 3001 and portal.duration == 24
    for t in ("BOOK", "CORPSE", "OINTMENT", "ALCHEMY", "LIFESAVER", "FURNISHING", "PRECIOUS", "MOUNT_FOOD"):
        _parse(object_type=t)
    obj = _parse(object_type="TRASH", rent=20000, durability=100, min_level=5, max_level=40, sex="female", material="METAL").objects[0]
    assert obj.rarity == "legendary" and obj.sex == "FEMALE" and _parse(object_type="TRASH", rent=-1).objects[0].rarity == "common"
    assert _parse(object_type="TRASH", rent=5000).objects[0].rarity == "rare"
    for bad in ({"rent": -2}, {"min_level": 0}, {"min_level": 9, "max_level": 3}, {"sex": "X"}, {"material": "WOOD"}):
        with pytest.raises(ValidationError):
            _parse(object_type="TRASH", **bad)


def test_portale_da_prototipo_ha_destinazione_e_durata() -> None:
    from pachimud.object.object import Object

    gate = Object.from_proto(_parse(object_type="PORTAL", duration=3, destination=77).objects[0])
    assert gate.state == {"portal_to": 77, "decay": 3}
