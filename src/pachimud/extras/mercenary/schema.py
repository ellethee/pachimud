"""Il campo `mercenary:` di un mob dell'agenzia dei mercenari (manuale del giocatore 9.3)."""

from pydantic import BaseModel, Field


class MercenaryProto(BaseModel):
    """Un mercenario assoldabile: quanto costa a ora-mud (il manuale non dice come si calcola: lo scrive chi costruisce)."""

    cost: int = Field(gt=0)
    """Monete d'oro per ogni ora-mud di servizio."""
