from dataclasses import dataclass, field
from collections.abc import MutableMapping
from weakref import WeakValueDictionary

from pachimud.common.helpers.area import area_from_filename
from pachimud.config import load_yaml
from pachimud.object.object import Object
from pachimud.server.base_manager import BaseManager
from pachimud.zone.zone import Zone

from .schema.loader_object import LoaderObjectsFile, ObjectProto


@dataclass(slots=True)
class ObjectManager(BaseManager):
    """Manages all objects in the game, providing access and operations for object retrieval, creation, and updates."""

    objects_protos: dict[int, ObjectProto] = field(default_factory=dict)

    objects: MutableMapping[int, Object] = field(default_factory=WeakValueDictionary)
    """Registro delle istanze, debole: un oggetto uscito dal mondo (distrutto, consumato) sparisce da solo."""
    next_instance_id: int = 0

    def get_next_instance_id(self) -> int:
        """Restituisce il prossimo id d'istanza libero e lo incrementa."""
        instance_id = self.next_instance_id
        self.next_instance_id += 1
        return instance_id

    def load_zone_objects(self, zone: Zone) -> None:
        """Carica i prototipi degli oggetti dai file `obj*.yaml` della zona, indicizzati per vnum."""
        for obj_file in zone.files("obj*.yaml"):
            obj = load_yaml(obj_file, LoaderObjectsFile)
            obj.area = obj.area or area_from_filename(obj_file, obj_file.stem)
            for o in obj.objects:
                self.objects_protos[o.vnum] = o

    def get_new_instance(self, obj_vnum: int) -> Object:
        """Crea e registra un'istanza dal prototipo `obj_vnum`; ValueError se il prototipo non esiste."""
        proto = self.objects_protos.get(obj_vnum)
        if proto is None:
            raise ValueError(f"Object prototype with vnum {obj_vnum} not found")
        instance_id = self.get_next_instance_id()
        obj = Object.from_proto(proto)
        obj.instance_id = instance_id
        self.objects[instance_id] = obj
        return obj
