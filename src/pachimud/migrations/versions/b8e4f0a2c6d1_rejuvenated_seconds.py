"""ringiovanimento: colonna rejuvenated_seconds del personaggio

Revision ID: b8e4f0a2c6d1
Revises: a7d3e9c1b5f0
Create Date: 2026-12-15 13:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'b8e4f0a2c6d1'
down_revision: Union[str, Sequence[str], None] = 'a7d3e9c1b5f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge `rejuvenated_seconds` (0 per i personaggi esistenti)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('rejuvenated_seconds', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    """Toglie la colonna."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('rejuvenated_seconds')
