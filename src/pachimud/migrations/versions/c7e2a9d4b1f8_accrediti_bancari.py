"""accrediti bancari giornalieri

`transfer_day`/`transfer_count`: il giorno reale (UTC, `AAAA-MM-GG`) e quanti accrediti ha gia' fatto in quel giorno (max 5).

Revision ID: c7e2a9d4b1f8
Revises: b5d9e1f3a7c2
Create Date: 2026-11-26 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c7e2a9d4b1f8'
down_revision: Union[str, Sequence[str], None] = 'b5d9e1f3a7c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('transfer_day', sa.String(), nullable=False, server_default=''))
        batch_op.add_column(sa.Column('transfer_count', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('transfer_count')
        batch_op.drop_column('transfer_day')
