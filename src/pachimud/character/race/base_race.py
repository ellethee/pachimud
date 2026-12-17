from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

from pachimud.character.schema.stats import Stats
from pachimud.common.helpers.enum_helpers import get_orred_flag
from pachimud.config.loader import load_yaml

from .enums import (
    AffectedByFlags,
    FormFlags,
    PartFlags,
    ResistanceFlags,
    SizeType,
)
from .schema.loader_race import LoaderRace, RaceBody, class_limit


@dataclass
class BaseRace:
    race_id: str = ""  # internal name of the race
    name: str = ""  # call name of the race
    mob_only: bool = True  # can be chosen by pcs
    affected_by: AffectedByFlags = AffectedByFlags(0)
    immunity: ResistanceFlags = ResistanceFlags(0)  # imm bits for the race
    resistance: ResistanceFlags = ResistanceFlags(0)  # res bits for the race
    vulnerability: ResistanceFlags = ResistanceFlags(0)  # vuln bits for the race
    form: FormFlags = FormFlags(0)  # default form flag for the race
    parts: PartFlags = PartFlags(0)  # default parts for the race

    description: str = ""  # testo mostrato nella creazione del personaggio
    who_name: str = ""  # short name for the race, max 8 characters
    points: int = 0  # cost in points of the race
    skills: list[str] = field(default_factory=list)  # bonus skills for the race
    stats: Stats = field(default_factory=Stats)  # starting stats
    max_stats: Stats = field(default_factory=Stats)  # maximum stats
    extra_training_cap: int = 0  # bonus flat al tetto di training per ogni stat (umano ROM: +1)
    size: SizeType = SizeType.MEDIUM  # size of the race
    start_room: int | None = None  # default starting room for the race
    class_max_level: dict[str, int] = field(default_factory=dict)  # vuoto = nessun limite; `"*"` = valore delle classi non elencate
    body: RaceBody | None = None  # altezza e peso alla creazione
    default_language: str = "common"
    class_skills: dict[str, dict[str, int]] = field(default_factory=dict)
    order: int | None = None
    class_choices: list[list[str]] = field(default_factory=list)  # combinazioni di classi ammesse alla creazione
    stat_modifiers: dict[str, int] = field(default_factory=dict)  # ritocchi ai punteggi alla creazione
    start_hp_bonus: int = 0
    move_modifier: int = 0
    kinds: tuple[str, ...] = ()  # categorie (`kinds.KINDS`); il significato dei campi da qui in poi e' in `LoaderRace`
    rideable: bool = False
    dragon: bool = False
    always_evil: bool = False
    hunt_multiplier: int = 1
    aquatic: bool = False
    web_immune: bool = False
    withers_in_sun: bool = False

    def class_limit(self, class_id: str) -> int:
        """Livello massimo della razza per la classe: la sua voce, altrimenti il jolly `*`, altrimenti 0 (non ammessa).
        Senza tabella `class_max_level` nessun limite (51)."""
        return class_limit(self.class_max_level, class_id)

    @classmethod
    def load_from_yaml(cls, path: str | Path) -> Self:
        """Carica la razza dal file YAML `path`, validandone i dati prima di costruirla."""
        return cls.from_loader(load_yaml(path, LoaderRace))

    @classmethod
    def from_loader(cls, data: LoaderRace) -> Self:
        """Una razza dai dati gia' validati."""
        self = cls(
            race_id=data.race_id,
            name=data.name,
            mob_only=True if data.mob_only is None else data.mob_only,
            affected_by=get_orred_flag(AffectedByFlags, data.affected_by),
            immunity=get_orred_flag(ResistanceFlags, data.immunity),
            resistance=get_orred_flag(ResistanceFlags, data.resistance),
            vulnerability=get_orred_flag(ResistanceFlags, data.vulnerability),
            form=get_orred_flag(FormFlags, data.form),
            parts=get_orred_flag(PartFlags, data.parts),
            description=data.description,
            who_name=data.who_name or data.name,
            points=data.points or 0,
            skills=data.skills or [],
            stats=data.stats or Stats(),
            max_stats=data.max_stats or Stats(),
            extra_training_cap=data.extra_training_cap or 0,
            size=getattr(SizeType, data.size or "MEDIUM", SizeType.MEDIUM),
            start_room=data.start_room or None,
            class_max_level=data.class_max_level,
            body=data.body,
            default_language=data.default_language,
            class_skills=data.class_skills,
            order=data.order,
            class_choices=data.class_choices,
            stat_modifiers=data.stat_modifiers,
            start_hp_bonus=data.start_hp_bonus,
            move_modifier=data.move_modifier,
            kinds=tuple(data.kinds),
            rideable=data.rideable,
            dragon=data.dragon,
            always_evil=data.always_evil,
            hunt_multiplier=data.hunt_multiplier,
            aquatic=data.aquatic,
            web_immune=data.web_immune,
            withers_in_sun=data.withers_in_sun,
        )
        return self
