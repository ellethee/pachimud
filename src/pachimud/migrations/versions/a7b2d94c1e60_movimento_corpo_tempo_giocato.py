"""punti movimento, altezza, peso e tempo giocato

Revision ID: a7b2d94c1e60
Revises: e5a1c9d37b42
Create Date: 2026-11-09 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7b2d94c1e60'
down_revision: Union[str, Sequence[str], None] = 'e5a1c9d37b42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = ('move_current', 'move_max', 'height', 'weight', 'played_seconds')


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        for name in COLUMNS:
            batch_op.add_column(sa.Column(name, sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        for name in COLUMNS:
            batch_op.drop_column(name)
