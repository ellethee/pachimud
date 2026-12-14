"""effetti temporanei del personaggio

Revision ID: a9e3c4d7f152
Revises: b8c3e05d2f71
Create Date: 2026-11-13 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9e3c4d7f152'
down_revision: Union[str, Sequence[str], None] = 'b8c3e05d2f71'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('affects', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('affects')
