"""rimuove strength_percentile

Revision ID: d2f5a8c1e3b9
Revises: c4d8e2b1f6a7
Create Date: 2026-10-30 17:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd2f5a8c1e3b9'
down_revision: Union[str, Sequence[str], None] = 'c4d8e2b1f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('strength_percentile')


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('strength_percentile', sa.Integer(), server_default='0', nullable=False))
