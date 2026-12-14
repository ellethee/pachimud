"""anime del Necromante: colonna souls del personaggio

Revision ID: e7d3a9c5b126
Revises: e3d0c1a5b413
Create Date: 2026-11-30 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e7d3a9c5b126'
down_revision: Union[str, Sequence[str], None] = 'e3d0c1a5b413'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge le anime immagazzinate (0 per i personaggi esistenti)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('souls', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    """Toglie la colonna."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('souls')
