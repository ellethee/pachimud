"""stanza di ritorno del personaggio (hometown)

`hometown`: la stanza a cui riporta `word of recall`.

Revision ID: b5d9e1f3a7c2
Revises: b5d9f1a3c7e8
Create Date: 2026-11-25 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'b5d9e1f3a7c2'
down_revision: Union[str, Sequence[str], None] = 'b5d9f1a3c7e8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('hometown', sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('hometown')
