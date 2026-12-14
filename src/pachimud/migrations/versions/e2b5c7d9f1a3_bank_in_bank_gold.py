"""unisce le monete in banca in bank_gold

Revision ID: e2b5c7d9f1a3
Revises: d1a4b6c8e2f5
Create Date: 2026-11-18 14:30:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'e2b5c7d9f1a3'
down_revision: Union[str, Sequence[str], None] = 'd1a4b6c8e2f5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Il saldo di `bank` si somma a `bank_gold` (la colonna che il modello gia' aveva) e `bank` sparisce."""
    op.execute("UPDATE player_character SET bank_gold = bank_gold + bank")
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('bank')


def downgrade() -> None:
    """Rimette `bank` a zero (il saldo resta in `bank_gold`)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('bank', sa.Integer(), nullable=False, server_default='0'))
