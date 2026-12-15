"""taglie e cacciatori: colonna JSON bounty del personaggio

Revision ID: e1b0a7c3d291
Revises: e6b2c8d4f1a9
Create Date: 2026-11-26 15:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e1b0a7c3d291'
down_revision: Union[str, Sequence[str], None] = 'e6b2c8d4f1a9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge le taglie (JSON, vuoto per i personaggi esistenti)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('bounty', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    """Toglie la colonna."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('bounty')
