"""sfide uno contro uno: colonna JSON duel del personaggio

Revision ID: e2c9b8d4f302
Revises: e1b0a7c3d291
Create Date: 2026-11-26 16:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e2c9b8d4f302'
down_revision: Union[str, Sequence[str], None] = 'e1b0a7c3d291'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge vittorie, sconfitte e punti-sfida (JSON, vuoto per i personaggi esistenti)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('duel', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    """Toglie la colonna."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('duel')
