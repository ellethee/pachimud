"""Stato persistente per personaggio del pacchetto: una tabella `ext_pacco_esempio` con una riga per personaggio (cancellata con lui)."""

from sqlalchemy.orm import Mapped, mapped_column

from pachimud.api import CharacterExt
from pachimud.database.base import Base


class PaccoState(CharacterExt, Base):
    """Quante volte il personaggio ha fischiato. Ogni colonna ha un `default`: la riga nasce solo quando lo stato cambia."""

    __tablename__ = "ext_pacco_esempio"

    whistles: Mapped[int] = mapped_column(default=0, nullable=False)
