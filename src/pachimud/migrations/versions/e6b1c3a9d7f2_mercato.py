"""Mercato: colonna JSON market del personaggio (punti, prestigio, bancarella, licenza)

Revision ID: e6b1c3a9d7f2
Revises: d4e7a1c9b358
Create Date: 2026-11-26 16:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e6b1c3a9d7f2'
down_revision: Union[str, Sequence[str], None] = 'd4e7a1c9b358'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge lo stato di mercato (JSON, vuoto per i personaggi esistenti)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('market', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    """Toglie la colonna."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('market')
