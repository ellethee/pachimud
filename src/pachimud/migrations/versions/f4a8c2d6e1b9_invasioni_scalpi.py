"""invasioni di zona: scalpi, rimanenza, totale e invasioni del personaggio

Revision ID: f4a8c2d6e1b9
Revises: e7d3a9c5b126
Create Date: 2026-11-30 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'f4a8c2d6e1b9'
down_revision: Union[str, Sequence[str], None] = 'e7d3a9c5b126'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge le colonne degli scalpi (0 per i personaggi esistenti)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('scalps', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('scalp_fraction', sa.Float(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('scalps_total', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('invasions_joined', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    """Toglie le colonne."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('invasions_joined')
        batch_op.drop_column('scalps_total')
        batch_op.drop_column('scalp_fraction')
        batch_op.drop_column('scalps')
