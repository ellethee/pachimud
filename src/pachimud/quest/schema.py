"""Lo schema YAML delle quest di zona e dei mob assegnatari di missioni (file `quest*.yaml` nella cartella della zona)."""

import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ObjectiveType = Literal["kill", "bring", "talk", "deliver", "visit"]
ID_PATTERN = r"^\w+$"
"""Gli id di quest, obiettivi e premi: parole senza spazi (`ravn_topi`)."""
ID_RE = re.compile(ID_PATTERN)


class QuestObjective(BaseModel):
    """Un obiettivo. `kill` e `visit` avanzano da soli; `bring` si verifica al completamento; `talk` e `deliver` li segna un trigger
    con `mpquest advance`."""

    id: str = Field(pattern=ID_PATTERN)
    """Unico dentro la quest; lo usa `mpquest advance`."""
    type: ObjectiveType
    """`kill` uccidere `count` mob `mob` (vale anche l'uccisione di un compagno di gruppo nella stanza); `bring` avere addosso `count`
    oggetti `object`; `talk` parlare con il mob `mob`; `deliver` consegnare `count` oggetti `object` al mob `mob`; `visit` entrare
    nella stanza `room`."""
    mob: int | None = None
    object: int | None = None
    room: int | None = None
    count: int = Field(default=1, ge=1)
    consume: bool = False
    """Solo `bring`: al completamento gli oggetti sono tolti dall'inventario."""
    text: str = ""
    """La riga mostrata da `quest info` (vuota: se ne ricava una dal tipo)."""

    @model_validator(mode="after")
    def _check(self) -> "QuestObjective":
        need = {"kill": ("mob",), "bring": ("object",), "talk": ("mob",), "deliver": ("mob", "object"), "visit": ("room",)}[self.type]
        for field in need:
            if getattr(self, field) is None:
                raise ValueError(f"un obiettivo {self.type} vuole il campo '{field}'")
        if self.type in ("talk", "visit") and self.count != 1:
            raise ValueError(f"un obiettivo {self.type} non ha 'count'")
        if self.consume and self.type != "bring":
            raise ValueError("'consume' vale solo per bring")
        return self


class QuestRewards(BaseModel):
    """I premi di una quest (tutti facoltativi)."""

    experience: int = Field(default=0, ge=0)
    gold: int = Field(default=0, ge=0)
    objects: list[int] = []
    """Vnum degli oggetti che finiscono nell'inventario."""


class QuestRequires(BaseModel):
    """Cosa serve per poter iniziare la quest (`mpquest give` la rifiuta altrimenti)."""

    level: int = Field(default=0, ge=0)
    classes: list[str] = []
    """Id di classe: basta averne una (anche di un multiclasse)."""
    quests: list[str] = []
    """Quest da aver gia' completato."""


class LoaderQuest(BaseModel):
    """Una quest di zona: la da' (`mpquest give`) un trigger di un mob, di un oggetto o di una stanza."""

    id: str = Field(pattern=ID_PATTERN)
    name: str
    description: str = ""
    requires: QuestRequires = QuestRequires()
    objectives: list[QuestObjective] = Field(min_length=1)
    rewards: QuestRewards = QuestRewards()
    repeat_rewards: bool = False
    """Falso (default): il premio c'e' solo la prima volta (la quest si puo' rigiocare); vero: a ogni completamento."""
    auto_complete: bool = False
    """Vero: la quest si completa appena sono fatti tutti gli obiettivi; falso: serve `mpquest complete` (di solito un mob a cui si torna)."""
    legend: bool = True
    """Conta per lo stato di Leggenda (tutte le quest di zona completate)."""
    complete_message: str = ""
    """Una riga mostrata al completamento, dopo `*** Hai completato con successo la quest: <nome> ***`."""

    @model_validator(mode="after")
    def _check(self) -> "LoaderQuest":
        ids = [o.id for o in self.objectives]
        if len(set(ids)) != len(ids):
            raise ValueError("gli id degli obiettivi devono essere diversi")
        return self


class MissionReward(BaseModel):
    """Un premio acquistabile coi punti missione (`missione compro`)."""

    id: str = Field(pattern=ID_PATTERN)
    """La parola che si scrive in `missione compro <id>`."""
    name: str
    object: int | None = None
    price: int = Field(ge=1)
    """Punti missione."""
    personal: bool = False
    """Vero: l'oggetto e' personale (`state["owner"]`): solo chi lo compra lo usa."""
    runes: int = Field(default=0, ge=0)
    """Rune date al posto o in aggiunta all'oggetto (estensione `runes`; se manca, il premio non si compra)."""

    @model_validator(mode="after")
    def _check(self) -> "MissionReward":
        if self.object is None and not self.runes:
            raise ValueError("un premio vuole 'object' o 'runes'")
        return self


class GeneratedTarget(BaseModel):
    """Il mob che il motore genera per la missione di un Adepto (livello minimo `min_level`): il prototipo `mob` nasce in una delle `rooms`
    con il livello di chi lo cerca (piu' `level_per_member` per ogni compagno di gruppo oltre il primo) e i punti ferita aumentati."""

    mob: int
    rooms: list[int] = Field(min_length=1)
    min_level: int = Field(default=41, ge=1)
    level_per_member: int = Field(default=0, ge=0)
    hp_percent_per_member: int = Field(default=100, ge=0)
    """Punti ferita in piu', in % di quelli del prototipo, per ogni compagno di gruppo oltre il primo."""


class LoaderMissionGiver(BaseModel):
    """Un mob assegnatario di missioni (Poldir, Ulav, Guelfus): i numeri li decide chi costruisce, il manuale non li fissa."""

    mob: int
    min_level: int = Field(default=6, ge=1)
    time_limit_minutes: int = Field(ge=1)
    """Minuti reali per completare la missione."""
    cooldown_minutes: int = Field(default=30, ge=0)
    """Minuti reali fra una missione completata e la richiesta della prossima."""
    mob_targets: list[int] = []
    """Vnum dei mob che la missione di tipo mob puo' chiedere di uccidere."""
    object_targets: list[int] = []
    """Vnum degli oggetti che la missione di tipo oggetto puo' chiedere di recuperare."""
    points_min: int = Field(ge=0)
    points_max: int = Field(ge=0)
    gold_min: int = Field(default=0, ge=0)
    gold_max: int = Field(default=0, ge=0)
    penalty_points: int = Field(default=0, ge=0)
    """Punti persi se la missione scade (il doppio se si rifiuta)."""
    generated: GeneratedTarget | None = None
    """Facoltativo: per gli Adepti la missione di tipo mob puo' essere un mob generato su misura."""
    rewards: list[MissionReward] = []

    @model_validator(mode="after")
    def _check(self) -> "LoaderMissionGiver":
        if not (self.mob_targets or self.object_targets or self.generated):
            raise ValueError("serve almeno un bersaglio (mob_targets o object_targets)")
        if self.points_min > self.points_max or self.gold_min > self.gold_max:
            raise ValueError("il minimo non puo' superare il massimo")
        return self


class LoaderQuestsFile(BaseModel):
    """Un file `quest*.yaml` di una zona."""

    quests: list[LoaderQuest] = []
    mission_givers: list[LoaderMissionGiver] = []
