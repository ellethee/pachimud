from collections.abc import MutableMapping
from dataclasses import dataclass, field
from pathlib import Path
from weakref import WeakValueDictionary

from pachimud.mob.mob import Mob
from pachimud.object.object import Object
from pachimud.zone.enums import ZoneResetMode
from pachimud.zone.room.room import Room


@dataclass(slots=True, frozen=True)
class ZoneReset:
    mobs: list["ZoneResetMob"] = field(default_factory=list)
    objects: list["ZoneResetObject"] = field(default_factory=list)
    doors: list["ZoneResetDoor"] = field(default_factory=list)


@dataclass(slots=True, frozen=True)
class ZoneResetContent:
    """Un oggetto senza stanza: dentro un contenitore o nell'inventario di un mob."""

    obj_vnum: int
    max_existing: int | None = None
    contains: list["ZoneResetContent"] = field(default_factory=list)
    repop_percent: list[float] = field(default_factory=list)


@dataclass(slots=True, frozen=True, kw_only=True)
class ZoneResetObject(ZoneResetContent):
    """Un oggetto a terra in una stanza."""

    room_vnum: int
    room_limit: int


@dataclass(slots=True, frozen=True)
class ZoneResetObjectInventory(ZoneResetContent):
    wear_slot: str | None = None
    """Posizione in cui lo indossa (es. `WIELD`); `None` = resta nell'inventario."""


@dataclass(slots=True, frozen=True)
class ZoneResetMob:
    mob_vnum: int
    max_existing: int
    room_vnum: int
    room_limit: int
    inventory: list[ZoneResetObjectInventory] = field(default_factory=list)
    repop_percent: list[float] = field(default_factory=list)


@dataclass(slots=True, frozen=True)
class ZoneResetDoor:
    room_vnum: int
    state: str = "OPEN"
    direction: str = "NORTH"


@dataclass(slots=True, frozen=True)
class Zone:
    zone_id: str = ""
    vnum: int = 0
    name: str = ""
    builder: str = ""
    description: str = ""
    bottom_vnum: int = 0
    top_vnum: int = 0
    email: str = ""
    difficulty: str = ""
    civilized: bool = False
    """In una zona civilizzata tutti capiscono chi parla (si parla in Comune a prescindere)."""
    max_level: int = 50
    """Livello massimo di accesso: chi e' piu' forte non vi entra a piedi da un'altra zona (`command/movement.py`)."""
    lifespan_minutes: int = 0
    reset_mode: ZoneResetMode = ZoneResetMode.NEVER
    climate: str = "temperate"
    prototypes_only: bool = False
    enabled: bool = True
    path: str = ""
    extra_paths: list[str] = field(default_factory=list)
    """Cartelle di estensioni della zona (`extends_zone` in un altro strato di contenuti): stanze, prototipi e reset si
    aggiungono a quelli della zona; stanze e prototipi con lo stesso vnum li sostituiscono."""

    @property
    def paths(self) -> list[Path]:
        """La cartella della zona e quelle delle sue estensioni, in ordine di applicazione."""
        return [Path(self.path), *map(Path, self.extra_paths)]

    def files(self, pattern: str) -> list[Path]:
        """I file che corrispondono a `pattern` (`room*.yaml`...) in tutte le cartelle della zona, in ordine."""
        return [f for path in self.paths for f in sorted(path.rglob(pattern))]

    rooms: dict[int, "Room"] = field(default_factory=dict)
    # objects_protos: dict[int, "ObjectProto"] = field(default_factory=dict)
    objects: MutableMapping[int, "Object"] = field(default_factory=WeakValueDictionary)  # debole: vedi `ObjectManager.objects`
    mobs: MutableMapping[int, "Mob"] = field(default_factory=WeakValueDictionary)  # debole: un mob morto o congedato sparisce da solo
    # mobs_protos: dict[int, "Mob"] = field(default_factory=dict)
    resets: ZoneReset = field(default_factory=ZoneReset)
