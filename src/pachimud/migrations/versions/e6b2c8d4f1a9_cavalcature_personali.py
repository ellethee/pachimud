"""cavalcature personali: colonna JSON personal_mounts del personaggio

Revision ID: e6b2c8d4f1a9
Revises: f2a8c5d1b7e4
Create Date: 2026-11-26 18:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e6b2c8d4f1a9'
down_revision: Union[str, Sequence[str], None] = 'f2a8c5d1b7e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge le cavalcature personali (JSON, vuoto per i personaggi esistenti)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('personal_mounts', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    """Toglie la colonna."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('personal_mounts')
