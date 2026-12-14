from dataclasses import dataclass, field
from logging import getLogger

from pachimud.config.layers import load_layered
from pachimud.server.base_manager import BaseManager

from .base_class import BaseClass
from .schema.loader_class import LoaderClass

log = getLogger(__name__)


@dataclass
class ClassManager(BaseManager):
    classes: dict[str, BaseClass] = field(default_factory=dict)

    def load_classes(self):
        """Legge le classi da ogni cartella di contenuti (`definition_roots`): le ultime sostituiscono o estendono le
        prime per id; una classe `disabled` toglie quella gia' definita."""
        roots = self.cfg.definition_roots
        log.info("Loading classes from: %s", [str(r / "classes") for r in roots])
        for class_id, data in load_layered(roots, "classes", "class_id").items():
            cls = BaseClass.from_loader(LoaderClass.model_validate(data))
            if cls.disabled:
                self.classes.pop(class_id, None)
                continue
            self.classes[class_id] = cls
            log.info("Loaded class: %s", cls.name)
