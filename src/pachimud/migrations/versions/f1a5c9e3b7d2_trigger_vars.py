"""variabili persistenti dei trigger: colonna JSON trigger_vars del personaggio

Revision ID: f1a5c9e3b7d2
Revises: e4b8c2d6f1a3
Create Date: 2026-12-14 20:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'f1a5c9e3b7d2'
down_revision: Union[str, Sequence[str], None] = 'e4b8c2d6f1a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge le variabili persistenti dei trigger (JSON, vuoto per i personaggi esistenti)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('trigger_vars', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    """Toglie la colonna."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('trigger_vars')
