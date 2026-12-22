from dataclasses import dataclass, field
from logging import getLogger
from typing import TYPE_CHECKING

import yaml

from pachimud.config.yaml_loader import YamlLoader

from pachimud.character.classes.overlay import apply_skill_overlay, load_class_overlays
from pachimud.config.layers import load_layered
from pachimud.server.base_manager import BaseManager
from pachimud.skill.schema.loader_skill import LoaderSkill

if TYPE_CHECKING:
    from pachimud.character.character import Character

log = getLogger(__name__)


@dataclass
class SkillManager(BaseManager):
    """Incantesimi e abilita' definiti in `skills/*.yaml` di ogni cartella di contenuti (a strati, per id)."""

    skills: dict[str, LoaderSkill] = field(default_factory=dict)
    _affect_skills: dict[str, LoaderSkill | None] = field(default_factory=dict, init=False, repr=False)
    """`affect_skill` gia' risolti (la ricerca scorre tutte le abilita'); si svuota quando le abilita' si rileggono."""

    def load_skills(self) -> None:
        """Legge gli strati in ordine: stesso id = sostituisce (o `extends`); `disabled` toglie."""
        classes = load_class_overlays(self.cfg.definition_roots)
        self._affect_skills.clear()
        for skill_id, data in load_layered(self.cfg.definition_roots, "skills", "skill_id", skip_dotted=True).items():
            apply_skill_overlay(skill_id, data, classes)
            skill = LoaderSkill.model_validate(data)
            if skill.disabled:
                self.skills.pop(skill_id, None)
            else:
                self.skills[skill_id] = skill
        self.load_translations()
        log.info("Loaded %d skills", len(self.skills))

    def load_translations(self) -> None:
        """File di sole traduzioni `skills/<id>.<lingua>.yaml` (es. `sneak.fr.yaml`) di ogni cartella, dopo gli strati: la sezione
        `messages` ha un testo semplice per chiave, che si aggiunge a quelli della skill per quella lingua. Una skill o una chiave
        sconosciuta e' un avviso (un refuso), non un errore."""
        default = getattr(self.cfg, "default_language", "en")
        for root in self.cfg.definition_roots:
            for path in sorted((root / "skills").glob("*.*.yaml")):
                skill_id, _, lang = path.name.removesuffix(".yaml").rpartition(".")
                skill = self.skills.get(skill_id)
                if skill is None:
                    log.warning("%s: la skill '%s' non esiste.", path, skill_id)
                    continue
                with open(path, encoding="utf-8") as file:
                    data = yaml.load(file, Loader=YamlLoader) or {}  # noqa: S506 - lettore sicuro, rifiuta le chiavi doppie
                for key, text in (data.get("messages") or {}).items():
                    if key not in skill.messages:
                        log.warning("%s: la skill '%s' non ha il testo '%s'.", path, skill_id, key)
                    current = skill.messages.get(key)
                    texts = {default: current} if isinstance(current, str) else dict(current or {})
                    skill.messages[key] = {**texts, lang: str(text)}

    def find(self, text: str) -> LoaderSkill | None:
        """Una voce dal nome (anche abbreviato) o dall'id."""
        text = text.lower().strip()
        by_id = self.skills.get(text.replace(" ", "_"))
        if by_id:
            return by_id
        skills = self.skills.values()  # prima il nome che si digita, poi quelli delle altre lingue
        return next((s for s in skills if s.name.lower().startswith(text)), None) or next(
            (s for s in skills if any(n.startswith(text) for n in s.names())), None
        )

    def affect_skill(self, name: str) -> LoaderSkill | None:
        """La magia che mette l'effetto `name` (per i messaggi di fine); la risposta si ricorda."""
        if name not in self._affect_skills:
            self._affect_skills[name] = next((s for s in self.skills.values() if name in s.affects or any(e.get("name") == name for e in s.effects)), None)
        return self._affect_skills[name]

    def known(self, character: "Character") -> list[LoaderSkill]:
        """Le voci che `character` conosce (imparate o con una percentuale), come le elenca `skills`; l'ordine e' quello in cui le ha."""
        known = [self.skills[s] for s in character.known_skill_ids if s in self.skills]
        return known + [self.skills[s] for s in character.skill_percentages if s in self.skills and s not in character.known_skill_ids]
