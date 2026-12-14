"""Valori ARMA e ARMATURA e orari del negozio (`hours`, `inventory_closed`)."""

from typing import Any

import pytest
from pydantic import ValidationError

from pachimud.fight import ranged
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import ArmorProto, WeaponProto
from pachimud.shop import keeper
from pachimud.shop.schema import ShopProto

_BASE: dict[str, Any] = dict(vnum=1, keywords="x", short_description="x", long_description="x")


def test_i_valori_nuovi_di_arma_e_armatura_sono_facoltativi() -> None:
    weapon = WeaponProto(object_type="WEAPON", **_BASE)
    armor = ArmorProto(object_type="ARMOR", **_BASE)
    assert weapon.break_chance == 0 and armor.max_armor_class is None and armor.decay_percent == 0
    with pytest.raises(ValidationError):
        WeaponProto(object_type="WEAPON", break_chance=101, **_BASE)


def test_un_arma_lanciata_si_spezza_con_la_sua_percentuale(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ranged, "randint", lambda lo, hi: 50)
    assert ranged._breaks(Object(WeaponProto(object_type="WEAPON", break_chance=60, **_BASE)))
    assert not ranged._breaks(Object(WeaponProto(object_type="WEAPON", break_chance=30, **_BASE)))
    assert not ranged._breaks(Object(WeaponProto(object_type="WEAPON", **_BASE)))  # 0: non si spezza mai


@pytest.mark.parametrize(
    "hour,minute,expected",
    [(7, 59, "not_yet"), (8, 0, None), (12, 59, None), (13, 0, "break"), (14, 59, "break"), (15, 0, None), (19, 59, None), (20, 0, "closed")],
)
def test_orari_hh_mm(hour: int, minute: int, expected: str | None) -> None:
    assert keeper.closed_reason(ShopProto(hours=["15:00-20:00", "08:00-13:00"]), hour, minute) == expected


def test_una_fascia_puo_passare_la_mezzanotte_e_il_formato_e_controllato() -> None:
    night = ShopProto(hours=["22:00-04:00"])
    assert keeper.closed_reason(night, 23) is None and keeper.closed_reason(night, 3) is None
    assert keeper.closed_reason(night, 12) is not None
    for bad in (["8-13"], ["25:00-26:00"], ["08:00-09:00", "10:00-11:00", "12:00-13:00"]):
        with pytest.raises(ValidationError):
            ShopProto(hours=bad)


def test_chiuso_per_inventario() -> None:
    assert keeper.closed_reason(ShopProto(inventory_closed=True), 12) == "inventory"
    assert keeper.closed_reason(ShopProto(), 12) is None
