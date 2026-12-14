"""pensione del personaggio (rent)

`rented_at` e `rent_cost`: quando il personaggio ha lasciato il gioco in una locanda (`rent`) o per un `forcerent`, e quanto costa
al giorno la custodia del suo equipaggiamento. Al rientro si addebitano i giorni trascorsi.

Revision ID: a4f7c1d9b3e6
Revises: f3c6d8e0a2b4
Create Date: 2026-11-18 15:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from pachimud.database.sa_helpers import UTCDateTime

# revision identifiers, used by Alembic.
revision: str = 'a4f7c1d9b3e6'
down_revision: Union[str, Sequence[str], None] = 'f3c6d8e0a2b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.add_column(sa.Column('rented_at', UTCDateTime(), nullable=True))
        batch_op.add_column(sa.Column('rent_cost', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_column('rent_cost')
        batch_op.drop_column('rented_at')
