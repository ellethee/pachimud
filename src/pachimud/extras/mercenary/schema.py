"""Il campo `mercenary:` di un mob dell'agenzia dei mercenari (manuale del giocatore 9.3)."""

from pydantic import BaseModel, Field


class MercenaryProto(BaseModel):
    """Un mercenario assoldabile: quanto costa a ora-mud (il manuale non dice come si calcola: lo scrive chi costruisce)."""

    cost: int = Field(gt=0)
    """Monete d'oro per ogni ora-mud di servizio."""


class AgencyProto(BaseModel):
    """L'agente di un'agenzia con mercenari a rotazione (spec `agente_mercenari`): quali prototipi usare e come si calcolano livello e costo."""

    pool: list[int] = Field(min_length=1)
    """Vnum dei prototipi di mob da cui nascono i mercenari generati (classe, razza e statistiche di base)."""
    slots: int = Field(default=3, ge=1)
    """Quanti mercenari generati offre l'agenzia."""
    rotate_hours: int = Field(default=6, ge=1)
    """Ogni quante ore-mud i mercenari non assoldati vengono sostituiti."""
    cost_per_level: int = Field(default=2, gt=0)
    """Monete d'oro l'ora per livello del mercenario generato."""
    level_bonus: int = Field(default=2, ge=0)
    """Livelli in piu' rispetto alla media del giocatore piu' forte collegato (i generati sono «mediamente migliori»)."""
