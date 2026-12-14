"""alias e prompt del giocatore

Revision ID: c9f3a5b7d2e4
Revises: b8e2d4f6a1c3
Create Date: 2026-11-18 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c9f3a5b7d2e4'
down_revision: Union[str, Sequence[str], None] = 'b8e2d4f6a1c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('aliases', sa.JSON(), nullable=False, server_default='{}'))
        batch_op.add_column(sa.Column('prompt', sa.String(), nullable=False, server_default=''))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('prompt')
        batch_op.drop_column('aliases')
