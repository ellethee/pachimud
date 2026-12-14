"""position come tipo enum in PostgreSQL

Le migrazioni crearono `player_character.position` come testo, mentre il modello usa un enum (`position_type`): su un
database PostgreSQL costruito solo con le migrazioni il salvataggio falliva. Qui la colonna diventa enum se ancora non
lo e' (un database creato con `pachimud db init` l'ha gia'). In SQLite non cambia nulla: un enum e' un testo.

Revision ID: f6a2c8d4e1b7
Revises: e3b7c1d5a902
Create Date: 2026-11-16 19:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from pachimud.character.enums import Position

# revision identifiers, used by Alembic.
revision: str = 'f6a2c8d4e1b7'
down_revision: Union[str, Sequence[str], None] = 'e3b7c1d5a902'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    udt = bind.execute(sa.text(
        "SELECT udt_name FROM information_schema.columns "
        "WHERE table_name = 'player_character' AND column_name = 'position'")).scalar()
    if udt == "position_type":
        return
    sa.Enum(Position, name="position_type").create(bind, checkfirst=True)
    op.execute("ALTER TABLE player_character ALTER COLUMN position TYPE position_type USING position::position_type")


def downgrade() -> None:
    """Downgrade schema."""
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("ALTER TABLE player_character ALTER COLUMN position TYPE VARCHAR USING position::text")
    op.execute("DROP TYPE IF EXISTS position_type")
