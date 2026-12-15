"""Il catalogo degli obiettivi di profilo, in `definitions/tables/objectives.yaml` a
strati (`config/tables.py`): un'estensione aggiunge un obiettivo con un id nuovo (nome e descrizione nei suoi cataloghi,
`objectives.items.<id>.name` e `.desc`).

Ogni obiettivo ha un `counter` (la grandezza che il gioco misura, `None` se il sistema che la produce non esiste ancora) e un `target`
(il traguardo finale, `None` se non e' noto). Qui restano il caricatore e gli indici."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field

from pachimud.config import tables


@dataclass(frozen=True)
class Objective:
    """Un obiettivo: id, grandezza misurata (o `None`), traguardo finale (o `None`) e se conta i personaggi distinti."""

    id: str
    counter: str | None = None
    target: int | None = None
    distinct: bool = False
    reward: dict[str, int] = field(default_factory=dict)
    """Cosa riceve il personaggio che completa l'obiettivo: `gold`, `quest_points`, `practices` (vedi `RewardEntry`)."""


class RewardEntry(BaseModel):
    """La ricompensa di un obiettivo: solo queste tre voci, che il personaggio che lo completa riceve una volta sola."""

    model_config = ConfigDict(extra="forbid")
    gold: int = Field(default=0, ge=0)
    quest_points: int = Field(default=0, ge=0)
    practices: int = Field(default=0, ge=0)


class ObjectiveEntry(BaseModel):
    """Una voce di `tables/objectives.yaml`."""

    counter: str | None = None
    """La grandezza che il gioco misura (`objectives.add(ch, <counter>)`); senza, l'obiettivo non si misura."""
    target: int | None = Field(default=None, ge=1)
    """Il traguardo finale (livello V); senza, l'obiettivo conta ma non si completa."""
    distinct: bool = False
    """Conta i personaggi distinti del profilo (`objectives.once`)."""
    reward: RewardEntry = Field(default_factory=RewardEntry)
    """Ricompensa al completamento (nessuna se omessa)."""


class ObjectivesFile(BaseModel):
    """`tables/objectives.yaml`: gli obiettivi per id, nell'ordine in cui si mostrano."""

    objectives: dict[str, ObjectiveEntry] = Field(default_factory=dict)


OBJECTIVES: list[Objective] = []
"""Gli obiettivi nell'ordine del catalogo (aggiornati sul posto a ogni caricamento, come gli indici sotto)."""
BY_ID: dict[str, Objective] = {}
BY_COUNTER: dict[str, list[Objective]] = {}


def _install(table: ObjectivesFile) -> None:
    """Copia il catalogo letto nella lista e negli indici."""
    OBJECTIVES[:] = [Objective(oid, e.counter, e.target, e.distinct, e.reward.model_dump(exclude_defaults=True)) for oid, e in table.objectives.items()]
    BY_ID.clear()
    BY_ID.update({o.id: o for o in OBJECTIVES})
    BY_COUNTER.clear()
    for obj in OBJECTIVES:
        if obj.counter:
            BY_COUNTER.setdefault(obj.counter, []).append(obj)


tables.register("objectives", ObjectivesFile, _install)
