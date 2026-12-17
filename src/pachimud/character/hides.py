"""Pelli e armature che `tan` ricava da un cadavere: il tipo di pelle dipende dalla razza e il livello del morto (dimezzato per
le razze piccole) da' la CA dell'oggetto. I dati stanno in `definitions/tables/tan.yaml`."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from pachimud.config import tables


class Hide(BaseModel):
    """La pelle di una razza."""

    model_config = ConfigDict(extra="forbid")

    hide: str
    """Il tipo di pelle (`human`, `dragon`...), come nei testi di `tan`."""
    halve: bool = False
    """Il livello del morto vale la meta'."""


class TanItem(BaseModel):
    """Una cosa che si puo' fare con una pelle."""

    model_config = ConfigDict(extra="forbid")

    vnum: int
    """Il prototipo dell'oggetto."""
    armor: int = 0
    """CA dell'oggetto in piu'."""
    bonus: int = 0
    """Bonus di CA in piu'."""


class TanFile(BaseModel):
    """`tables/tan.yaml`."""

    model_config = ConfigDict(extra="forbid")

    default: Hide
    """La pelle delle razze che non sono in `races`."""
    races: dict[str, Hide]
    items: dict[str, TanItem]


HIDES: dict[str, Hide] = {}
"""Razza -> pelle."""
KINDS: dict[str, TanItem] = {}
"""La parola di `tan <cadavere> <cosa>` -> l'oggetto che ne esce."""
_default: list[Hide] = []


def _install(table: TanFile) -> None:
    """Copia nelle strutture del modulo il catalogo fuso dagli strati."""
    HIDES.clear()
    HIDES.update({race.lower(): hide for race, hide in table.races.items()})
    KINDS.clear()
    KINDS.update(table.items)
    _default[:] = [table.default]


def hide_for(race_id: str) -> tuple[str, bool]:
    """Tipo di pelle (`human`, `dragon`...) e se il livello si dimezza."""
    found = HIDES.get((race_id or "").lower(), _default[0])
    return found.hide, found.halve


def armor_values(level: int, halve: bool, kind: str, bonus: int) -> tuple[int, int]:
    """(CA dell'oggetto, bonus di CA) per `kind` dal `level` del morto: `lev/10` per entrambi, `bonus` in piu' al bonus (il `tan_bonus` della classe: ranger 1), poi
    la correzione del tipo; mai sotto zero. Una borsa non ha CA."""
    level = level // 2 if halve else level
    acapply = acbonus = level // 10
    acbonus += bonus
    acapply, acbonus = max(acapply, 0), max(acbonus, 0)
    item = KINDS[kind]
    return max(acapply + item.armor, 0), max(acbonus + item.bonus, 0)


tables.register("tan", TanFile, _install)
