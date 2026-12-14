"""rune accumulate dal personaggio (manuale 10.1.3)

Revision ID: f2a8c5d1b7e4
Revises: e6b1c3a9d7f2
Create Date: 2026-11-26 17:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'f2a8c5d1b7e4'
down_revision: Union[str, Sequence[str], None] = 'e6b1c3a9d7f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge il contatore delle rune (zero per i personaggi esistenti)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('runes', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    """Toglie la colonna."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('runes')
