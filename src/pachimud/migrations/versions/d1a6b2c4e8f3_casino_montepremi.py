"""montepremi del casino: tabella ext_casino (estensione casino)

Revision ID: d1a6b2c4e8f3
Revises: c9f5a1b3d7e2
Create Date: 2026-12-15 21:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd1a6b2c4e8f3'
down_revision: Union[str, Sequence[str], None] = 'c9f5a1b3d7e2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Crea `ext_casino` (una riga con il montepremi); se esiste gia' (creata da `db init`) non fa nulla."""
    if 'ext_casino' in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        'ext_casino',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('pool', sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    """Toglie la tabella."""
    op.drop_table('ext_casino')
