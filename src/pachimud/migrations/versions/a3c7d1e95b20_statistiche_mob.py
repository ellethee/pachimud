"""statistiche dei mob

Revision ID: a3c7d1e95b20
Revises: f608a52c9ecf
Create Date: 2026-10-30 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a3c7d1e95b20'
down_revision: Union[str, Sequence[str], None] = 'f608a52c9ecf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('mob_prototype', schema=None) as batch_op:
        batch_op.add_column(sa.Column('strength', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('dexterity', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('constitution', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('intelligence', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('wisdom', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('charisma', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('mob_prototype', schema=None) as batch_op:
        batch_op.drop_column('charisma')
        batch_op.drop_column('wisdom')
        batch_op.drop_column('intelligence')
        batch_op.drop_column('constitution')
        batch_op.drop_column('dexterity')
        batch_op.drop_column('strength')
