from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Self

from pachimud.config.loader import load_yaml

from .schema.loader_class import ClassAttacks, ClassFaith, ClassMana, ClassTitle, HpGain, LevelLoss, LoaderClass, StartHp


@dataclass
class BaseClass:
    class_id: str = ""
    name: str = ""
    description: str = ""
    abbreviation: str = ""
    disabled: bool = False
    index: int | None = None
    """`*_LEVEL_IND`; il bit multiclasse e' `1 << index`."""
    attrs_priority: list[str] = field(default_factory=list)
    saving_throws: dict[str, list[int]] = field(default_factory=dict)
    """Tiro salvezza per tipo e livello; vuoto = nessuna tabella."""
    exp_per_level: list[int] = field(default_factory=list)
    """Esperienza totale per raggiungere il livello (indice = livello); vuota = nessuna tabella."""
    titles: list[ClassTitle] = field(default_factory=list)
    """Titolo per livello (indice = livello)."""
    thac0: list[int] = field(default_factory=list)
    """`thaco` per livello: piu' basso e' meglio."""
    level_loss: LevelLoss | None = None
    hp_gain: HpGain | None = None
    start_hp: StartHp | None = None
    mana: ClassMana | None = None
    magic_order: int | None = None
    cast_order: int | None = None
    abilities: list[str] = field(default_factory=list)
    """Capacita' della classe (`backstab`, `bash`, `memorize`...): cio' che i comandi controllano al posto dell'id."""
    memorize_refusal: str | None = None
    pure_move_bonus: int = 0
    variant: str | None = None
    start_alignment: int | None = None
    # Le regole di classe in dati (F12.1; descritte in `LoaderClass`).
    attacks: ClassAttacks | None = None
    to_hit_bonus: str | None = None
    hold_immune_level: int | None = None
    affects: list[str] = field(default_factory=list)
    affects_min_alignment: int | None = None
    faith: ClassFaith | None = None
    outdoors_only: list[str] = field(default_factory=list)
    hunt_multiplier: int = 1
    tan_bonus: int = 0
    poses: str | None = None
    spell_column: int | None = None
    letters: str = ""
    poverty_below: int | None = None
    rent_max_items: int | None = None

    def exp_to_next_level(self, level: int, experience: int) -> int:
        """Esperienza che manca al livello successivo: negativa se l'ha gia' superata (si continua a guadagnare finche'
        non si fa `gain` in gilda, fino a un punto sotto il livello dopo, vedi `leveling.gain_exp`); 0 al livello massimo o senza tabella."""
        if level + 1 >= len(self.exp_per_level):
            return 0
        return self.exp_per_level[level + 1] - experience

    @classmethod
    def load_from_yaml(cls, path: str | Path) -> Self:
        """Carica la classe dal file YAML `path`, validandone i dati prima di costruirla."""
        return cls.from_loader(load_yaml(path, LoaderClass))

    @classmethod
    def from_loader(cls, data: LoaderClass) -> Self:
        """Una classe dai dati gia' validati: i campi con lo stesso nome."""
        return cls(**{f.name: getattr(data, f.name) for f in fields(cls) if f.name != "disabled"}, disabled=bool(data.disabled))
