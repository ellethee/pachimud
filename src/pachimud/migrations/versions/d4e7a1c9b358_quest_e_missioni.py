"""quest di zona e missioni: colonne JSON quests e missions del personaggio

Revision ID: d4e7a1c9b358
Revises: b5d9e1f3a7c2
Create Date: 2026-11-26 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'd4e7a1c9b358'
down_revision: Union[str, Sequence[str], None] = 'a1c4e7b2d935'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge lo stato delle quest di zona e delle missioni (JSON, vuoto per i personaggi esistenti)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('quests', sa.JSON(), nullable=False, server_default='{}'))
        batch_op.add_column(sa.Column('missions', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    """Toglie le due colonne."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('missions')
        batch_op.drop_column('quests')
