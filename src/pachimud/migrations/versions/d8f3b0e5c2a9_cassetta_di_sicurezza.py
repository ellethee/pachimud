"""cassetta di sicurezza della banca

`safe_box`: gli oggetti custoditi nella cassetta (JSON come `inventory`); `NULL` se il personaggio non l'ha comprata.

Revision ID: d8f3b0e5c2a9
Revises: c7e2a9d4b1f8
Create Date: 2026-11-26 11:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd8f3b0e5c2a9'
down_revision: Union[str, Sequence[str], None] = 'c7e2a9d4b1f8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('safe_box', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('safe_box')
