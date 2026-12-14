"""obiettivi di profilo: colonna JSON objectives dell'account

Revision ID: e3d0c1a5b413
Revises: e2c9b8d4f302
Create Date: 2026-11-26 17:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e3d0c1a5b413'
down_revision: Union[str, Sequence[str], None] = 'e2c9b8d4f302'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge i contatori degli obiettivi di profilo (JSON, vuoto per gli account esistenti)."""
    with op.batch_alter_table('account', schema=None) as batch_op:
        batch_op.add_column(sa.Column('objectives', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    """Toglie la colonna."""
    with op.batch_alter_table('account', schema=None) as batch_op:
        batch_op.drop_column('objectives')
