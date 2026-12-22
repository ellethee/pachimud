"""toglie la colonna layout del personaggio (configurazione del client grafico italiano, set GMCP tolto)

Revision ID: f3c8d4e6a0b5
Revises: e2b7c3d5f9a4
Create Date: 2026-12-22 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f3c8d4e6a0b5'
down_revision: Union[str, Sequence[str], None] = 'e2b7c3d5f9a4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Toglie `layout` (i dati della configurazione del client italiano si perdono: il server non li usa piu')."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('layout')


def downgrade() -> None:
    """Rimette `layout` (JSON, vuoto)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('layout', sa.JSON(), nullable=False, server_default='{}'))
