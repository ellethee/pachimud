from dataclasses import dataclass, field
from logging import getLogger

from pachimud.character.classes.overlay import apply_race_overlay, load_class_overlays
from pachimud.config.layers import load_layered
from pachimud.server.base_manager import BaseManager

from .base_race import BaseRace
from .schema.loader_race import LoaderRace

log = getLogger(__name__)


@dataclass
class RaceManager(BaseManager):
    races: dict[str, BaseRace] = field(default_factory=dict)

    def load_races(self):
        """Legge le razze da ogni cartella di contenuti (`definition_roots`): le ultime sostituiscono o estendono le
        prime per id."""
        roots = self.cfg.definition_roots
        log.info("Loading races from: %s", [str(r / "races") for r in roots])
        classes = load_class_overlays(roots)
        for race_id, data in load_layered(roots, "races", "race_id").items():
            apply_race_overlay(race_id, data, classes)
            race = BaseRace.from_loader(LoaderRace.model_validate(data))
            race.start_room = race.start_room or self.cfg.start_room
            self.races[race_id] = race
            log.info("Loaded race: %s", race.name)
