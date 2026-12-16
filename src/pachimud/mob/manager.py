import logging
from dataclasses import dataclass, field

from pachimud.common.helpers.area import area_from_filename
from pachimud.config import load_yaml
from pachimud.server.base_manager import BaseManager
from pachimud.zone.zone import Zone

from .mob import Mob
from .schema.loader_mob import LoaderMob, LoaderMobsFile

log = logging.getLogger(__name__)


@dataclass
class MobManager(BaseManager):
    """Manages all mobs in the game, providing access and operations for mob retrieval, creation, and updates."""

    mobs: dict[int, "Mob"] = field(default_factory=dict)
    mobs_protos: dict[int, "LoaderMob"] = field(default_factory=dict)
    next_instance_id: int = 1

    def get_next_instance_id(self) -> int:
        """Restituisce il prossimo id d'istanza libero e lo incrementa."""
        instance_id = self.next_instance_id
        self.next_instance_id += 1
        return instance_id

    def load_zone_mobs(self, zone: "Zone") -> None:
        """Carica i prototipi dei mob dai file `mob*.yaml` della zona, indicizzati per vnum."""
        for mob_file in zone.files("mob*.yaml"):
            mob_data = load_yaml(mob_file, LoaderMobsFile)
            mob_data.area = mob_data.area or area_from_filename(mob_file, mob_file.stem)
            for m in mob_data.mobs:
                self.mobs_protos[m.vnum] = m

    def get_new_instance(self, vnum: int) -> Mob | None:
        """Istanza nuova del mob `vnum` (None se il prototipo manca); razza sconosciuta: ne usa una valida."""
        proto = self.mobs_protos.get(vnum)
        if not proto:
            return None
        instance = Mob.from_proto(proto)

        if (
            instance.race_id not in self.srv.race_manager.races
        ):  # razza non piu' esistente (es. rimossa): si riparte da una valida
            fallback = (
                "human" if "human" in self.srv.race_manager.races else next(iter(self.srv.race_manager.races))
            )
            if instance.race_id is not None:  # senza `race_id` e' un mob comune, non un errore
                log.warning("%s ha la razza sconosciuta %r: ora %s.", instance.name, instance.race_id, fallback)
            instance.race_id = fallback
        instance.ensure_body(
            self.srv.race_manager.races.get(instance.race_id or ""), self.srv.class_manager.classes
        )
        instance.instance_id = self.get_next_instance_id()
        instance.srv = self.srv
        self.mobs[instance.instance_id] = instance
        return instance
