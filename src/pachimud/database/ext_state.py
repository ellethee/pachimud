"""Base delle tabelle di stato per personaggio delle estensioni (`ext_<nome>`, una riga per personaggio)."""

from __future__ import annotations

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column


class CharacterExt:
    """Mixin: la chiave primaria e' `character_id`, chiave esterna di `player_character.id` con `ondelete=CASCADE`.

        class RunesState(CharacterExt, Base):
            __tablename__ = "ext_runes"
            runes: Mapped[int] = mapped_column(default=0)

    Ogni colonna deve avere un default (`default=...`): la riga di un personaggio nuovo parte da li' e non si scrive finche' non cambia."""

    character_id: Mapped[int] = mapped_column(ForeignKey("player_character.id", ondelete="CASCADE"), primary_key=True)
