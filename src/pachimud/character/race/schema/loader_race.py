from typing import Optional

from pydantic import BaseModel, Field

from pachimud.character.race.kinds import Kind
from pachimud.config.balance import balance
from pachimud.character.schema.stats import Stats


def class_limit(table: dict[str, int], class_id: str) -> int:
    """Livello massimo per la classe in una tabella `class_max_level`: la voce, altrimenti il jolly `"*"`, altrimenti 0;
    tabella vuota = nessun limite (il primo livello da immortale, `balance.levels.low_immortal`)."""
    return table.get(class_id, table.get("*", 0)) if table else balance.levels.low_immortal


class BodyRange(BaseModel):
    """Altezza (cm) e peso (kg) di un personaggio nuovo: un valore a caso fra minimo e massimo."""

    height: tuple[int, int]
    weight: tuple[int, int]


class RaceBody(BaseModel):
    male: BodyRange
    female: BodyRange


class LoaderRace(BaseModel):
    race_id: str
    name: str
    description: str
    mob_only: Optional[bool] = False
    disabled: bool = False
    """Con `disabled: true` in uno strato la razza non c'e' piu' (come per le classi)."""
    immunity: Optional[list[str]] = []
    resistance: Optional[list[str]] = []
    vulnerability: Optional[list[str]] = []
    form: Optional[list[str]] = []
    actual_form: Optional[list[str]] = []
    parts: Optional[list[str]] = []
    affected_by: Optional[list[str]] = []
    skills: Optional[list[str]] = []
    stats: Optional[Stats] = None
    max_stats: Optional[Stats] = None
    extra_training_cap: Optional[int] = 0
    size: Optional[str] = "MEDIUM"
    who_name: Optional[str] = ""
    points: Optional[int] = 0
    start_room: Optional[int] = None
    class_max_level: dict[str, int] = {}
    """Livello massimo per classe (0 = classe non ammessa alla creazione). Vuoto: nessun limite. La chiave jolly `"*"` vale per le classi non elencate
    (una classe nuova non va aggiunta a ogni razza); senza jolly una classe che manca vale 0."""
    body: Optional[RaceBody] = None
    default_language: str = "common"
    """Lingua parlata alla creazione."""
    class_skills: dict[str, dict[str, int]] = {}
    """Per classe, le percentuali di partenza delle sue competenze secondo la razza (il ladro)."""
    order: Optional[int] = None
    """Posizione nell'elenco delle razze alla creazione; `None`: in fondo."""
    class_choices: list[list[str]] = []
    """Le sole combinazioni di classi (anche multiclasse) scelte alla creazione. Vuoto: ogni
    classe ammessa da `class_max_level`, da sola."""
    stat_modifiers: dict[str, int] = {}
    """Ritocchi ai punteggi di un personaggio nuovo (es. elfo: `dexterity: 1`)."""
    start_hp_bonus: int = 0
    """Punti ferita in piu' al primo livello (mezzo gigante: 15)."""
    move_modifier: int = 0
    """Ritocco al movimento massimo (`move_limit`: nano -35, elfo +20)."""
    kinds: list[Kind] = []
    """Le categorie della razza: contano per `consider <tipo>` e per le magie che valgono solo su animali, non morti..."""
    rideable: bool = False
    """I mob di questa razza si possono cavalcare."""
    dragon: bool = False
    """E' un drago: cavalcarlo e' una prova di volonta' e ucciderlo conta per l'obiettivo dei cacciatori di draghi."""
    always_evil: bool = False
    """L'allineamento resta -1000, qualunque cosa faccia."""
    hunt_multiplier: int = Field(default=1, ge=1)
    """Moltiplica la distanza a cui si seguono le tracce (elfo: 2), come quello delle classi."""
    aquatic: bool = False
    """Un mob di questa razza non esce dall'acqua."""
    web_immune: bool = False
    """La ragnatela di `web` non fa nulla."""
    withers_in_sun: bool = False
    """`sunray` fa il danno pieno, anche a chi supera il tiro salvezza."""
