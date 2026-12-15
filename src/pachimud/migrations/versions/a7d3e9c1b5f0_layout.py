"""configurazione del client grafico italiano: colonna JSON layout del personaggio

Revision ID: a7d3e9c1b5f0
Revises: f1a5c9e3b7d2
Create Date: 2026-12-15 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'a7d3e9c1b5f0'
down_revision: Union[str, Sequence[str], None] = 'f1a5c9e3b7d2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge `layout` (JSON, vuoto per i personaggi esistenti)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('layout', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    """Toglie la colonna."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('layout')
